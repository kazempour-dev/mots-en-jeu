"""The pages that somebody sees about their own account."""

import time

import segno
from django.contrib import messages
from django.contrib.auth import logout
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.accounts import devices, email_codes, services, teachers, two_steps
from apps.accounts.domain.totp import setup_address
from apps.accounts.first_steps import TOUR, find_first_steps
from apps.accounts.forms import (
    CodeForm,
    PasswordForm,
    ProfileForm,
    TeacherRequestForm,
    TwoStepMethodForm,
)
from apps.accounts.models import TWO_STEPS_PASSED, TwoStepMethod, User
from apps.core.errors import BusinessError
from apps.core.permissions import (
    before_two_steps,
    current_user,
    signed_in_required,
    teacher_required,
)
from apps.core.selectors import get_site_settings
from apps.games.domain.states import State
from apps.games.selectors import real_games_of

# In the session, between the password and the first code.
SETUP = "two_step_setup"
SETUP_SECONDS = 15 * 60


@signed_in_required
@require_safe
def dashboard(request: HttpRequest) -> HttpResponse:
    user = current_user(request)
    context = {
        "steps": find_first_steps(user),
        "tour": TOUR if user.is_teacher else (),
        "running": real_games_of(user).exclude(state=State.FINISHED).filter(teacher=user),
        "request_waits": not user.is_teacher and teachers.pending_request(user) is not None,
        "request_count": teachers.list_pending_requests().count() if user.is_admin else 0,
        # The help page restarts the tour with this address.
        "starts_tour": user.is_teacher and (user.tour_seen_at is None or "visite" in request.GET),
    }
    return render(request, "accounts/dashboard.html", context)


@teacher_required
@require_POST
def finish_tour(request: HttpRequest) -> HttpResponse:
    services.finish_tour(current_user(request))
    return HttpResponse(status=204)


@signed_in_required
@require_http_methods(["GET", "POST"])
def ask_to_teach(request: HttpRequest) -> HttpResponse:
    """« Je suis enseignant », with the name of the school."""
    user = current_user(request)
    if user.is_teacher:
        return redirect("accounts:dashboard")
    form = TeacherRequestForm(request.POST or None)
    if form.is_valid():
        try:
            is_accepted = teachers.ask_to_teach(user.pk, form.cleaned_data["school"])
        except BusinessError as error:
            form.add_error(None, str(error))
        else:
            messages.success(
                request,
                "Bienvenue ! Votre accès enseignant est prêt."
                if is_accepted
                else "Votre demande est envoyée. Vous recevrez la réponse par e-mail.",
            )
            return redirect("accounts:dashboard")
    context = {"form": form, "is_waiting": teachers.pending_request(user) is not None}
    return render(request, "accounts/ask_to_teach.html", context)


@signed_in_required
@require_http_methods(["GET", "POST"])
def profile(request: HttpRequest) -> HttpResponse:
    # A separate instance keeps a refused name out of the page header.
    user = get_object_or_404(User, pk=current_user(request).pk)
    form = ProfileForm(request.POST or None, instance=user)
    if form.is_valid():
        services.rename_user(user, form.cleaned_data["name"])
        messages.success(request, "Votre profil est enregistré.")
        return redirect("accounts:profile")
    context = {
        "form": form,
        "codes_left": two_steps.count_recovery_codes(user),
        "devices": devices.list_devices(user),
        "may_trust_devices": devices.may_trust_devices(user),
    }
    return render(request, "accounts/profile.html", context)


@signed_in_required
@never_cache
@require_safe
def two_step_offer(request: HttpRequest) -> HttpResponse:
    """Shown once, after the first login. Nothing here is required."""
    address = request.GET.get("next", "")
    is_safe = url_has_allowed_host_and_scheme(address, allowed_hosts=None)
    context = {"next": address if is_safe else reverse("accounts:dashboard")}
    return render(request, "accounts/two_step_offer.html", context)


@signed_in_required
@before_two_steps
@never_cache
@require_http_methods(["GET", "POST"])
def two_step_setup(request: HttpRequest) -> HttpResponse:
    """Ask for the method and the password, then for a first code."""
    user = current_user(request)
    if user.two_steps_since is not None:
        if user.has_passed_two_steps(request.session):
            return redirect("accounts:profile")
        # This session only knows the password: it must not see or change anything.
        logout(request)
        return redirect("accounts:login")
    if "restart" in request.POST:
        request.session.pop(SETUP, None)
        return redirect("accounts:two_step_setup")
    method = _chosen_method(request, user)
    if method is None:
        return _choose_method(request, user)
    if "resend" in request.POST and method == TwoStepMethod.EMAIL:
        _send_first_code(request, user)
        return redirect("accounts:two_step_setup")
    form = CodeForm(request.POST or None)
    if form.is_valid():
        try:
            codes = two_steps.enable(user.pk, form.cleaned_data["code"], method)
        except BusinessError as error:
            form.add_error("code", str(error))
        else:
            del request.session[SETUP]
            request.session[TWO_STEPS_PASSED] = True
            return render(request, "accounts/recovery_codes.html", {"codes": codes})
    context: dict[str, object] = {"form": form, "by_email": method == TwoStepMethod.EMAIL}
    if method == TwoStepMethod.APP:
        key = two_steps.prepare_key(user)
        address = setup_address(key, account=user.email, site=get_site_settings().site_name)
        context |= {
            "key": " ".join(key[start : start + 4] for start in range(0, len(key), 4)),
            "qr_code": segno.make(address, micro=False).svg_data_uri(scale=5, light="white"),
        }
    return render(request, "accounts/two_step_setup.html", context)


def _chosen_method(request: HttpRequest, user: User) -> TwoStepMethod | None:
    """The method chosen with the password a few minutes ago."""
    started = request.session.get(SETUP)
    if started is None or time.time() - started["at"] > SETUP_SECONDS:
        return None
    method = TwoStepMethod(started["method"])
    return None if user.is_admin and method != TwoStepMethod.APP else method


def _choose_method(request: HttpRequest, user: User) -> HttpResponse:
    form = TwoStepMethodForm(request.POST or None, user=user)
    if form.is_valid():
        method = form.cleaned_data.get("method", TwoStepMethod.APP)
        request.session[SETUP] = {"method": method, "at": time.time()}
        if method == TwoStepMethod.EMAIL:
            _send_first_code(request, user)
        return redirect("accounts:two_step_setup")
    return render(request, "accounts/two_step_method.html", {"form": form})


def _send_first_code(request: HttpRequest, user: User) -> None:
    try:
        email_codes.send_code(user)
    except BusinessError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"Un code est parti vers {user.email}.")


@signed_in_required
@require_POST
def forget_device(request: HttpRequest) -> HttpResponse:
    """Remove one device, or all of them with the other button."""
    number = request.POST.get("device", "")
    user = current_user(request)
    if number.isdecimal():
        devices.remove_devices(user, int(number))
        messages.success(request, "Cet appareil devra de nouveau donner un code.")
    elif "all" in request.POST:
        devices.remove_devices(user)
        messages.success(request, "Tous vos appareils devront de nouveau donner un code.")
    return redirect("accounts:profile")


@signed_in_required
@never_cache
@require_http_methods(["GET", "POST"])
def recovery_codes(request: HttpRequest) -> HttpResponse:
    """New codes, for example when the paper is lost. The old ones stop working."""
    user = current_user(request)
    form = PasswordForm(request.POST or None, user=user)
    if user.two_steps_since is None:
        return redirect("accounts:profile")
    if form.is_valid():
        codes = two_steps.renew_recovery_codes(user.pk)
        return render(request, "accounts/recovery_codes.html", {"codes": codes})
    context = {
        "title": "Créer de nouveaux codes de secours",
        "text": "Vos anciens codes ne fonctionneront plus.",
        "action": "Créer les codes",
        "form": form,
    }
    return render(request, "accounts/confirm_password.html", context)


@signed_in_required
@require_http_methods(["GET", "POST"])
def two_step_disable(request: HttpRequest) -> HttpResponse:
    form = PasswordForm(request.POST or None, user=current_user(request))
    if form.is_valid():
        try:
            two_steps.disable(current_user(request).pk)
        except BusinessError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "La connexion en deux étapes est désactivée.")
        return redirect("accounts:profile")
    context = {
        "title": "Désactiver la connexion en deux étapes",
        "text": "Votre mot de passe suffira de nouveau pour vous connecter.",
        "action": "Désactiver",
        "form": form,
    }
    return render(request, "accounts/confirm_password.html", context)
