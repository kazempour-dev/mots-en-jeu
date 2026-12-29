"""Opening an account, changing its address and closing it, without an administrator."""

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_not_required
from django.db import transaction
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.accounts import registration as services
from apps.accounts.forms import ChangeEmailForm, PasswordForm, RegistrationForm
from apps.accounts.models import Role, User
from apps.accounts.views.login import finish_login
from apps.core.errors import BusinessError
from apps.core.permissions import admin_required, current_user, signed_in_required
from apps.core.ratelimit import RateLimit, client_address, take_turn
from apps.core.selectors import get_site_settings
from apps.games.services.safety import end_games_of, forget_member

HOUR = 60 * 60
# A whole class may share one address.
REGISTER_PER_ADDRESS = RateLimit("register-address", 40, HOUR)
REGISTER_PER_EMAIL = RateLimit("register-email", 3, 24 * HOUR)
CONFIRM_PER_LINK = RateLimit("register-confirm", 10, HOUR)
CONFIRM_PER_ADDRESS = RateLimit("register-confirm-address", 100, HOUR)
CHANGE_PER_ACCOUNT = RateLimit("email-change", 5, 24 * HOUR)
NEW_CHECK = (
    "Avec une nouvelle adresse, votre accès enseignant doit être vérifié de nouveau. En attendant, "
    "vos classes et vos rapports sont gardés, mais vous ne pouvez pas les ouvrir."
)
TOO_MANY = "accounts/too_many_attempts.html"


@login_not_required
@never_cache
@require_http_methods(["GET", "POST"])
def register(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")
    if not get_site_settings().registration_is_open:
        return render(request, "accounts/registration_closed.html")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST":
        if not take_turn(REGISTER_PER_ADDRESS, client_address(request)):
            return render(request, TOO_MANY, status=429)
        if form.is_trapped:
            # A program filled the hidden field. It learns nothing.
            return redirect("accounts:registration_sent")
    if form.is_valid():
        email = form.cleaned_data["email"]
        # Beyond the limit, the answer stays the same and no message leaves.
        if take_turn(REGISTER_PER_EMAIL, email):
            services.register(
                email=email,
                public_name=form.cleaned_data["public_name"],
                password=form.cleaned_data["password"],
            )
        return redirect("accounts:registration_sent")
    return render(request, "accounts/register.html", {"form": form})


@login_not_required
@never_cache
@require_http_methods(["GET", "POST"])
def confirm_registration(request: HttpRequest, token: str) -> HttpResponse:
    """The password is asked again: a mail program that opens links confirms nothing."""
    asked = services.find_registration(token)
    if asked is None:
        return render(request, "accounts/registration_invalid.html", status=410)
    form = PasswordForm(request.POST or None, user=None)
    if form.is_valid():
        address = client_address(request)
        within = take_turn(CONFIRM_PER_LINK, token)
        if not take_turn(CONFIRM_PER_ADDRESS, address) or not within:
            return render(request, TOO_MANY, status=429)
        try:
            user = services.confirm_registration(
                token=token, password=form.cleaned_data["password"]
            )
        except BusinessError as error:
            form.add_error("password", str(error))
        else:
            messages.success(request, f"Bienvenue, {user.public_name} ! Votre compte est prêt.")
            return finish_login(request, user, reverse("accounts:dashboard"))
    return render(request, "accounts/confirm_registration.html", {"form": form, "asked": asked})


@signed_in_required
@never_cache
@require_http_methods(["GET", "POST"])
def change_email(request: HttpRequest) -> HttpResponse:
    user = current_user(request)
    form = ChangeEmailForm(request.POST or None, user=user)
    if form.is_valid():
        if not take_turn(CHANGE_PER_ACCOUNT, str(user.pk)):
            return render(request, TOO_MANY, status=429)
        try:
            services.ask_email_change(user, form.cleaned_data["email"])
        except BusinessError as error:
            form.add_error("email", str(error))
        else:
            messages.success(
                request,
                "Si cette adresse est libre, un message y arrive dans quelques minutes. "
                "Votre adresse change quand vous ouvrez son lien.",
            )
            return redirect("accounts:profile")
    check = NEW_CHECK if user.role == Role.TEACHER else ""
    context = {
        "title": "Changer d'adresse e-mail",
        "text": f"Votre adresse actuelle : {user.email}. {check}",
        "action": "Envoyer le lien",
        "form": form,
    }
    return render(request, "accounts/confirm_password.html", context)


@signed_in_required
@never_cache
@require_http_methods(["GET", "POST"])
def confirm_email_change(request: HttpRequest, token: str) -> HttpResponse:
    user = current_user(request)
    change = services.find_email_change(user, token)
    if change is None:
        return render(request, "accounts/registration_invalid.html", status=410)
    if request.method == "POST":
        try:
            services.confirm_email_change(user.pk, token)
        except BusinessError as error:
            messages.error(request, str(error))
        else:
            was_teacher = user.is_teacher
            user.refresh_from_db()
            messages.success(request, "Votre nouvelle adresse est confirmée.")
            if was_teacher and not user.is_teacher:
                messages.info(
                    request,
                    "L'accès enseignant doit être vérifié avec cette adresse. La demande est "
                    "envoyée. Vos classes et vos rapports sont gardés.",
                )
        return redirect("accounts:profile")
    context = {
        "title": "Confirmer cette adresse ?",
        "text": f"Votre compte utilisera {change.email} pour la connexion et les messages.",
        "action": "Confirmer",
        "back_url": reverse("accounts:profile"),
    }
    return render(request, "components/confirm.html", context)


@signed_in_required
@never_cache
@require_http_methods(["GET", "POST"])
def close_account(request: HttpRequest) -> HttpResponse:
    user = current_user(request)
    if not services.may_close_alone(user):
        # Teachers read in their profile how to ask for it.
        raise Http404
    form = PasswordForm(request.POST or None, user=user)
    if form.is_valid():
        with transaction.atomic():
            forget_member(user)
            services.erase_account(user.pk, by=user)
        logout(request)
        messages.success(request, "Votre compte est supprimé.")
        return redirect("core:home")
    context = {
        "title": "Supprimer mon compte",
        "text": "Votre nom et votre adresse e-mail sont effacés définitivement. "
        "Vos quiz, vos questions privées et vos parties sont supprimés. "
        "Vos contributions dans la communauté restent, avec la mention « Compte supprimé ».",
        "action": "Supprimer mon compte",
        "form": form,
    }
    return render(request, "accounts/confirm_password.html", context)


@admin_required
@require_http_methods(["GET", "POST"])
def erase_user(request: HttpRequest, user_id: int) -> HttpResponse:
    """For somebody who asks for it by email."""
    user = get_object_or_404(User, pk=user_id, erased_at=None)
    if request.method == "POST":
        try:
            with transaction.atomic():
                end_games_of(user)
                if services.may_close_alone(user):
                    forget_member(user)
                services.erase_account(user_id, by=current_user(request))
        except BusinessError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "Le compte est supprimé.")
        return redirect("accounts:users")
    context = {
        "title": f"Supprimer le compte de {user.name} ?",
        "text": f"Le nom et l'adresse {user.email} sont effacés définitivement. Ce que cette "
        "personne a créé reste, avec la mention « Compte supprimé ». "
        "Pour bloquer un compte, choisissez plutôt « Désactiver ».",
        "action": "Supprimer définitivement",
        "back_url": reverse("accounts:users"),
    }
    return render(request, "components/confirm.html", context)
