from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.forms import PasswordChangeForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.accounts import services
from apps.accounts.first_steps import find_first_steps
from apps.accounts.forms import (
    AcceptInvitationForm,
    InvitationForm,
    LoginForm,
    ProfileForm,
    ResetPasswordForm,
)
from apps.accounts.models import Invitation, User, normalize_email
from apps.accounts.selectors import find_usable_invitation, list_pending_invitations, list_users
from apps.core.errors import BusinessError
from apps.core.permissions import admin_required, current_user
from apps.core.ratelimit import RateLimit, client_address, is_exceeded, record_attempt

QUARTER_HOUR = 15 * 60
# A whole school may share one address, so the limits per address are much higher.
LOGIN_PER_ACCOUNT = RateLimit("login-account", 10, QUARTER_HOUR)
LOGIN_PER_ADDRESS = RateLimit("login-address", 100, QUARTER_HOUR)
RESET_PER_ACCOUNT = RateLimit("reset-account", 3, QUARTER_HOUR)
RESET_PER_ADDRESS = RateLimit("reset-address", 30, QUARTER_HOUR)


class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def post(self, request: HttpRequest, *args: object, **kwargs: object) -> HttpResponse:
        address = client_address(request)
        account = f"{normalize_email(request.POST.get('username', ''))}|{address}"
        if is_exceeded(LOGIN_PER_ACCOUNT, account) or is_exceeded(LOGIN_PER_ADDRESS, address):
            return render(request, "accounts/too_many_attempts.html", status=429)
        response = super().post(request, *args, **kwargs)
        if not request.user.is_authenticated:
            record_attempt(LOGIN_PER_ACCOUNT, account)
            record_attempt(LOGIN_PER_ADDRESS, address)
        return response


class PasswordResetView(auth_views.PasswordResetView):
    template_name = "accounts/password_reset.html"
    email_template_name = "accounts/emails/password_reset.txt"
    subject_template_name = "accounts/emails/password_reset_subject.txt"
    form_class = ResetPasswordForm
    success_url = reverse_lazy("accounts:password_reset_done")

    def form_valid(self, form: PasswordResetForm) -> HttpResponse:
        address = client_address(self.request)
        account = normalize_email(form.cleaned_data["email"])
        limited = is_exceeded(RESET_PER_ACCOUNT, account) or is_exceeded(RESET_PER_ADDRESS, address)
        if limited:
            # Same answer as usual, so that nothing reveals whether the account exists.
            return HttpResponseRedirect(self.get_success_url())
        record_attempt(RESET_PER_ACCOUNT, account)
        record_attempt(RESET_PER_ADDRESS, address)
        return super().form_valid(form)


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:login")

    def form_valid(self, form: SetPasswordForm) -> HttpResponse:
        messages.success(self.request, "Votre mot de passe est modifié. Connectez-vous.")
        return super().form_valid(form)


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form: PasswordChangeForm) -> HttpResponse:
        messages.success(self.request, "Votre mot de passe est modifié.")
        return super().form_valid(form)


@login_not_required
@require_http_methods(["GET", "POST"])
def technical_admin_login(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        # A signed-in teacher would otherwise be redirected in a loop.
        raise PermissionDenied
    return redirect_to_login(request.GET.get("next", "/technique/"))


@login_not_required
@require_http_methods(["GET", "POST"])
def accept_invitation(request: HttpRequest, token: str) -> HttpResponse:
    invitation = find_usable_invitation(token)
    if invitation is None:
        return render(request, "accounts/invitation_invalid.html", status=410)

    form = AcceptInvitationForm(request.POST or None, email=invitation.email)
    if form.is_valid():
        try:
            user = services.accept_invitation(
                token=token,
                name=form.cleaned_data["name"],
                password=form.cleaned_data["password"],
            )
        except BusinessError as error:
            form.add_error(None, str(error))
        else:
            login(request, user)
            messages.success(request, "Bienvenue ! Votre compte est prêt.")
            return redirect("accounts:dashboard")
    return render(
        request, "accounts/accept_invitation.html", {"form": form, "invitation": invitation}
    )


@require_safe
def dashboard(request: HttpRequest) -> HttpResponse:
    return render(
        request, "accounts/dashboard.html", {"steps": find_first_steps(current_user(request))}
    )


@require_http_methods(["GET", "POST"])
def profile(request: HttpRequest) -> HttpResponse:
    # A separate instance keeps a refused name out of the page header.
    user = get_object_or_404(User, pk=current_user(request).pk)
    form = ProfileForm(request.POST or None, instance=user)
    if form.is_valid():
        services.rename_user(user, form.cleaned_data["name"])
        messages.success(request, "Votre profil est enregistré.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form})


@admin_required
@require_http_methods(["GET", "POST"])
def users(request: HttpRequest) -> HttpResponse:
    form = InvitationForm(request.POST or None)
    if form.is_valid():
        try:
            invitation = services.invite_user(
                email=form.cleaned_data["email"],
                role=form.cleaned_data["role"],
                invited_by=current_user(request),
            )
        except BusinessError as error:
            form.add_error("email", str(error))
        else:
            _report_delivery(request, invitation)
            return redirect("accounts:users")
    context = {"form": form, "users": list_users(), "invitations": list_pending_invitations()}
    return render(request, "accounts/users.html", context)


@admin_required
@require_POST
def resend_invitation(request: HttpRequest, invitation_id: int) -> HttpResponse:
    try:
        invitation = services.resend_invitation(invitation_id)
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
            services.cancel_invitation(invitation_id)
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
            services.deactivate_user(user_id)
        except BusinessError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f"Le compte de {user.name} est désactivé.")
        return redirect("accounts:users")
    context = {
        "title": "Désactiver ce compte ?",
        "text": f"{user.name} ({user.email}) ne pourra plus se connecter. "
        "Ses données sont conservées et vous pourrez réactiver le compte.",
        "action": "Désactiver le compte",
        "back_url": reverse("accounts:users"),
    }
    return render(request, "components/confirm.html", context)


@admin_required
@require_POST
def reactivate_user(request: HttpRequest, user_id: int) -> HttpResponse:
    user = get_object_or_404(User, pk=user_id)
    services.reactivate_user(user_id)
    messages.success(request, f"Le compte de {user.name} est réactivé.")
    return redirect("accounts:users")


def _report_delivery(request: HttpRequest, invitation: Invitation) -> None:
    if invitation.email_sent_at:
        messages.success(request, f"L'invitation est envoyée à {invitation.email}.")
    else:
        messages.error(
            request,
            f"L'invitation pour {invitation.email} est créée, mais l'e-mail n'est pas parti. "
            "Essayez de la renvoyer.",
        )
