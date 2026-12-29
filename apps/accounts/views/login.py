"""Signing in, invitations and passwords."""

import time
from typing import Any
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
)
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.crypto import constant_time_compare
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.accounts import email_codes, services, two_steps
from apps.accounts.browsers import is_known_browser, remember_browser
from apps.accounts.devices import (
    is_trusted_device,
    may_trust_devices,
    remove_devices,
    trust_device,
)
from apps.accounts.emails import send_new_browser_email
from apps.accounts.forms import (
    AcceptInvitationForm,
    LoginCodeForm,
    LoginForm,
    ResetPasswordForm,
)
from apps.accounts.models import TWO_STEPS_PASSED, TwoStepMethod, User, normalize_email
from apps.accounts.selectors import find_usable_invitation
from apps.core.errors import BusinessError
from apps.core.permissions import current_user, signed_in_required
from apps.core.ratelimit import RateLimit, client_address, is_exceeded, record_attempt, take_turn

QUARTER_HOUR = 15 * 60
# A whole school may share one address, so the limits per address are much higher.
LOGIN_PER_ACCOUNT = RateLimit("login-account", 10, QUARTER_HOUR)
LOGIN_PER_ADDRESS = RateLimit("login-address", 100, QUARTER_HOUR)
# Guesses spread over many addresses. Beyond this, the account accepts one attempt now and then,
# and a browser that already signed in is never slowed down: nobody can lock somebody else out.
LOGIN_ANYWHERE = RateLimit("login-anywhere", 30, 60 * 60)
LOGIN_SLOW = RateLimit("login-slow", 1, 20)
CODE_PER_ACCOUNT = RateLimit("login-code", 10, QUARTER_HOUR)
RESET_PER_ACCOUNT = RateLimit("reset-account", 3, QUARTER_HOUR)
RESET_PER_ADDRESS = RateLimit("reset-address", 30, QUARTER_HOUR)


# Set after the right password, until the code is given.
PENDING = "pending_login"
PENDING_SECONDS = 10 * 60


class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def post(self, request: HttpRequest, *args: object, **kwargs: object) -> HttpResponse:
        address = client_address(request)
        email = normalize_email(request.POST.get("username", ""))
        account = f"{email}|{address}"
        if (
            is_exceeded(LOGIN_PER_ACCOUNT, account)
            or is_exceeded(LOGIN_PER_ADDRESS, address)
            or self._is_slowed_down(email)
        ):
            return render(request, "accounts/too_many_attempts.html", status=429)
        return super().post(request, *args, **kwargs)

    def _is_slowed_down(self, email: str) -> bool:
        if not is_exceeded(LOGIN_ANYWHERE, email):
            return False
        user = User.objects.filter(email=email).first()
        if user and is_known_browser(self.request, user):
            return False
        return not take_turn(LOGIN_SLOW, email)

    def form_invalid(self, form: AuthenticationForm) -> HttpResponse:
        address = client_address(self.request)
        email = normalize_email(self.request.POST.get("username", ""))
        record_attempt(LOGIN_PER_ACCOUNT, f"{email}|{address}")
        record_attempt(LOGIN_PER_ADDRESS, address)
        record_attempt(LOGIN_ANYWHERE, email)
        return super().form_invalid(form)

    def form_valid(self, form: AuthenticationForm) -> HttpResponse:
        user = form.get_user()
        assert isinstance(user, User)  # noqa: S101 - the only model of accounts
        if user.two_steps_since is None:
            return finish_login(self.request, user, self.get_success_url())
        if is_trusted_device(self.request, user):
            return finish_login(self.request, user, self.get_success_url(), passed_two_steps=True)
        self.request.session[PENDING] = {
            "user": user.pk,
            "password": user.get_session_auth_hash(),
            "started_at": time.time(),
            "next": self.get_success_url(),
        }
        if user.two_steps_method == TwoStepMethod.EMAIL:
            _send_code(self.request, user)
        return redirect("accounts:login_code")


@login_not_required
@never_cache
@require_http_methods(["GET", "POST"])
def login_code(request: HttpRequest) -> HttpResponse:
    """The second step: nobody is signed in before the code is right."""
    pending = request.session.get(PENDING)
    user = _find_pending_user(pending)
    if pending is None or user is None:
        request.session.pop(PENDING, None)
        messages.info(request, "Entrez d'abord votre adresse e-mail et votre mot de passe.")
        return redirect("accounts:login")
    account = str(user.pk)
    by_email = user.two_steps_method == TwoStepMethod.EMAIL
    if by_email and "resend" in request.POST:
        _send_code(request, user)
        return redirect("accounts:login_code")
    form = LoginCodeForm(request.POST or None, may_remember=may_trust_devices(user))
    if form.is_valid():
        if is_exceeded(CODE_PER_ACCOUNT, account):
            return render(request, "accounts/too_many_attempts.html", status=429)
        if two_steps.check_code(user.pk, form.cleaned_data["code"]):
            del request.session[PENDING]
            response = finish_login(request, user, pending["next"], passed_two_steps=True)
            if form.cleaned_data.get("remember"):
                trust_device(request, response, user)
            return response
        record_attempt(CODE_PER_ACCOUNT, account)
        form.add_error("code", "Ce code n'est pas juste, il a déjà servi ou il n'est plus valable.")
    context = {"form": form, "by_email": by_email, "email": user.email}
    return render(request, "accounts/login_code.html", context)


def _send_code(request: HttpRequest, user: User) -> None:
    try:
        email_codes.send_code(user)
    except BusinessError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Un code est parti vers votre adresse e-mail.")


def _find_pending_user(pending: dict[str, Any] | None) -> User | None:
    if pending is None or time.time() - pending["started_at"] > PENDING_SECONDS:
        return None
    user = User.objects.filter(pk=pending["user"], is_active=True).first()
    if user is None or user.two_steps_since is None:
        return None
    same_password = constant_time_compare(user.get_session_auth_hash(), pending["password"])
    return user if same_password else None


def finish_login(
    request: HttpRequest, user: User, address: str, *, passed_two_steps: bool = False
) -> HttpResponse:
    """Open the session, then go to this address of the site."""
    is_new_browser = not is_known_browser(request, user)
    login(request, user)
    if passed_two_steps:
        request.session[TWO_STEPS_PASSED] = True
    if is_new_browser and (user.is_admin or passed_two_steps):
        send_new_browser_email(user)
    if not user.is_admin and user.two_steps_since is None and user.two_steps_offered_at is None:
        two_steps.note_offer(user)
        address = f"{reverse('accounts:two_step_offer')}?{urlencode({'next': address})}"
    response = HttpResponseRedirect(address)
    remember_browser(request, response, user)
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
        assert isinstance(form.user, User)  # noqa: S101 - the only model of accounts
        remove_devices(form.user)
        return super().form_valid(form)


@method_decorator(signed_in_required, name="dispatch")
class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form: PasswordChangeForm) -> HttpResponse:
        messages.success(self.request, "Votre mot de passe est modifié.")
        remove_devices(current_user(self.request))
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
            messages.success(request, "Bienvenue ! Votre compte est prêt.")
            return finish_login(request, user, reverse("accounts:dashboard"))
    return render(
        request, "accounts/accept_invitation.html", {"form": form, "invitation": invitation}
    )
