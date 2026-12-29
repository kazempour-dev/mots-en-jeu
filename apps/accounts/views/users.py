"""Accounts and invitations, for administrators."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from apps.accounts import services, teachers, two_steps
from apps.accounts.forms import InvitationForm
from apps.accounts.models import Invitation, Role, User
from apps.accounts.selectors import list_pending_invitations, list_users
from apps.core.errors import BusinessError
from apps.core.permissions import admin_required, current_user
from apps.games.services.safety import end_games_of

PAGE_SIZE = 50


@admin_required
@require_http_methods(["GET", "POST"])
def users(request: HttpRequest) -> HttpResponse:
    form = InvitationForm(request.POST or None, invited_by=current_user(request))
    if form.is_valid():
        try:
            invitation = services.invite_user(
                email=form.cleaned_data["email"],
                role=form.cleaned_data.get("role", Role.TEACHER),
                invited_by=current_user(request),
            )
        except BusinessError as error:
            form.add_error("email", str(error))
        else:
            _report_delivery(request, invitation)
            return redirect("accounts:users")
    actor = current_user(request)
    page = Paginator(list_users(), PAGE_SIZE).get_page(request.GET.get("page"))
    context = {
        "form": form,
        "accounts": [
            (
                account,
                services.possible_roles(account, by=actor),
                services.may_manage(actor, account),
            )
            for account in page
        ],
        "page": page,
        "invitations": list_pending_invitations(),
        "requests": teachers.list_pending_requests(),
    }
    return render(request, "accounts/users.html", context)


@admin_required
@require_POST
def resend_invitation(request: HttpRequest, invitation_id: int) -> HttpResponse:
    try:
        invitation = services.resend_invitation(invitation_id, by=current_user(request))
    except BusinessError as error:
        messages.error(request, str(error))
    else:
        _report_delivery(request, invitation)
    return redirect("accounts:users")


@admin_required
@require_http_methods(["GET", "POST"])
def cancel_invitation(request: HttpRequest, invitation_id: int) -> HttpResponse:
    invitation = get_object_or_404(Invitation, pk=invitation_id)
    if request.method == "POST":
        try:
            services.cancel_invitation(invitation_id, by=current_user(request))
        except BusinessError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "L'invitation est annulée.")
        return redirect("accounts:users")
    context = {
        "title": "Annuler cette invitation ?",
        "text": f"Le lien envoyé à {invitation.email} ne fonctionnera plus.",
        "action": "Annuler l'invitation",
        "back_url": reverse("accounts:users"),
    }
    return render(request, "components/confirm.html", context)


@admin_required
@require_http_methods(["GET", "POST"])
def deactivate_user(request: HttpRequest, user_id: int) -> HttpResponse:
    user = get_object_or_404(User, pk=user_id)
    if request.method == "POST":
        try:
            services.deactivate_user(user_id, by=current_user(request))
            end_games_of(user)
        except BusinessError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f"Le compte de {user.name} est désactivé.")
        return redirect("accounts:users")
    context = {
        "title": "Désactiver ce compte ?",
        "text": f"{user.name} ({user.email}) ne pourra plus se connecter. "
        "Ses parties en cours s'arrêtent. "
        "Ses données sont conservées et vous pourrez réactiver le compte.",
        "action": "Désactiver le compte",
        "back_url": reverse("accounts:users"),
    }
    return render(request, "components/confirm.html", context)


@admin_required
@require_POST
def reactivate_user(request: HttpRequest, user_id: int) -> HttpResponse:
    user = get_object_or_404(User, pk=user_id)
    try:
        services.reactivate_user(user_id, by=current_user(request))
    except BusinessError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"Le compte de {user.name} est réactivé.")
    return redirect("accounts:users")


@admin_required
@require_http_methods(["GET", "POST"])
def change_role(request: HttpRequest, user_id: int) -> HttpResponse:
    """Appoint or remove an administrator or a teacher."""
    user = get_object_or_404(User, pk=user_id)
    asked = request.GET.get("role", "")
    role = next(
        (r for r in services.possible_roles(user, by=current_user(request)) if r == asked), None
    )
    if role is None:
        raise PermissionDenied
    if request.method == "POST":
        try:
            services.change_role(user_id, role, by=current_user(request))
        except BusinessError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f"Nouveau rôle de {user.name} : {role.label.lower()}.")
        return redirect("accounts:users")
    context = {
        "title": f"Changer le rôle de {user.name} ?",
        "text": f"{user.name} ({user.email}) aura le rôle « {role.label} ». "
        "Ses données sont conservées.",
        "action": "Changer le rôle",
        "back_url": reverse("accounts:users"),
    }
    return render(request, "components/confirm.html", context)


@admin_required
@require_POST
def decide_teacher(request: HttpRequest, request_id: int) -> HttpResponse:
    """« Accepter » or « Refuser », on the list of the requests."""
    try:
        found = teachers.decide(
            request_id, accept="accept" in request.POST, by=current_user(request)
        )
    except BusinessError as error:
        messages.error(request, str(error))
    else:
        answer = (
            "a maintenant l'accès enseignant" if found.is_accepted else "garde un compte membre"
        )
        messages.success(
            request, f"{found.user.name} {answer}. Un e-mail part vers cette personne."
        )
    return redirect("accounts:users")


@admin_required
@require_http_methods(["GET", "POST"])
def reset_two_steps(request: HttpRequest, user_id: int) -> HttpResponse:
    """For a colleague who lost both the phone and the recovery codes."""
    user = get_object_or_404(User, pk=user_id)
    if not services.may_manage(current_user(request), user):
        raise PermissionDenied
    if request.method == "POST":
        two_steps.reset(user_id)
        messages.success(request, f"{user.name} peut se connecter avec son seul mot de passe.")
        return redirect("accounts:users")
    context = {
        "title": "Supprimer la deuxième étape de connexion ?",
        "text": f"Vérifiez d'abord que la demande vient bien de {user.name} ({user.email}). "
        "Son mot de passe suffira jusqu'à une nouvelle configuration.",
        "action": "Supprimer la deuxième étape",
        "back_url": reverse("accounts:users"),
    }
    return render(request, "components/confirm.html", context)


def _report_delivery(request: HttpRequest, invitation: Invitation) -> None:
    if invitation.email_sent_at:
        messages.success(request, f"L'invitation est envoyée à {invitation.email}.")
    else:
        messages.error(
            request,
            f"L'invitation pour {invitation.email} est créée, mais l'e-mail n'est pas parti. "
            "Essayez de la renvoyer.",
        )
