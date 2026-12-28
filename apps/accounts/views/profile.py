"""The pages that somebody sees about their own account."""

import segno
from django.contrib import messages
from django.contrib.auth import logout
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.accounts import services, two_steps
from apps.accounts.domain.totp import setup_address
from apps.accounts.first_steps import TOUR, find_first_steps
from apps.accounts.forms import CodeForm, PasswordForm, ProfileForm
from apps.accounts.models import TWO_STEPS_PASSED, User
from apps.core.errors import BusinessError
from apps.core.permissions import (
    before_two_steps,
    current_user,
    signed_in_required,
    teacher_required,
)
from apps.core.selectors import get_site_settings


@signed_in_required
@require_safe
def dashboard(request: HttpRequest) -> HttpResponse:
    user = current_user(request)
    if not user.is_teacher:
        return redirect("community:list")
    context = {
        "steps": find_first_steps(user),
        "tour": TOUR,
        # The help page restarts the tour with this address.
        "starts_tour": user.tour_seen_at is None or "visite" in request.GET,
    }
    return render(request, "accounts/dashboard.html", context)


@teacher_required
@require_POST
def finish_tour(request: HttpRequest) -> HttpResponse:
    services.finish_tour(current_user(request))
    return HttpResponse(status=204)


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
    context = {"form": form, "codes_left": two_steps.count_recovery_codes(user)}
    return render(request, "accounts/profile.html", context)


@signed_in_required
@before_two_steps
@never_cache
@require_http_methods(["GET", "POST"])
def two_step_setup(request: HttpRequest) -> HttpResponse:
    """Show the QR code for the app, and start asking for codes once a first one is right."""
    user = current_user(request)
    if user.two_steps_since is not None:
        if user.has_passed_two_steps(request.session):
            return redirect("accounts:profile")
        # This session only knows the password: it must not see or change anything.
        logout(request)
        return redirect("accounts:login")
    form = CodeForm(request.POST or None)
    if form.is_valid():
        try:
            codes = two_steps.enable(user.pk, form.cleaned_data["code"])
        except BusinessError as error:
            form.add_error("code", str(error))
        else:
            request.session[TWO_STEPS_PASSED] = True
            return render(request, "accounts/recovery_codes.html", {"codes": codes})
    key = two_steps.prepare_key(user)
    address = setup_address(key, account=user.email, site=get_site_settings().site_name)
    context = {
        "form": form,
        "key": " ".join(key[start : start + 4] for start in range(0, len(key), 4)),
        "qr_code": segno.make(address, micro=False).svg_data_uri(scale=5, light="white"),
    }
    return render(request, "accounts/two_step_setup.html", context)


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
