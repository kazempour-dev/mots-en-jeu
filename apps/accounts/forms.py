from concurrent.futures import ThreadPoolExecutor
from typing import Any

from django import forms
from django.conf import settings
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm

from apps.accounts.models import Invitation, User, normalize_email
from apps.core.selectors import get_site_settings

# One worker is enough: few people reset their password at the same time.
reset_mail_sender = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reset-mail")


class LoginForm(AuthenticationForm):
    username = forms.EmailField(
        label="Adresse e-mail",
        widget=forms.EmailInput(attrs={"autocomplete": "username", "autofocus": True}),
    )
    error_messages = {
        "invalid_login": "Adresse e-mail ou mot de passe incorrect.",
        "inactive": "Adresse e-mail ou mot de passe incorrect.",
    }


class ResetPasswordForm(PasswordResetForm):
    """Django's form, with links built from the configured public address."""

    email = forms.EmailField(
        label="Adresse e-mail",
        max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )

    def save(self, *args: Any, **kwargs: Any) -> None:
        scheme, _, domain = settings.PUBLIC_BASE_URL.partition("://")
        kwargs["domain_override"] = domain
        kwargs["use_https"] = scheme == "https"
        kwargs["extra_email_context"] = {"public_name": get_site_settings().site_name}
        super().save(*args, **kwargs)

    def send_mail(self, *args: Any, **kwargs: Any) -> None:
        # Waiting for the mail server would make the answer slower for existing accounts only.
        reset_mail_sender.submit(super().send_mail, *args, **kwargs)


class InvitationForm(forms.ModelForm):
    class Meta:
        model = Invitation
        fields = ["email", "role"]

    def clean_email(self) -> str:
        return normalize_email(self.cleaned_data["email"])


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["name"]
        widgets = {"name": forms.TextInput(attrs={"autocomplete": "name"})}


class AcceptInvitationForm(forms.Form):
    name = forms.CharField(
        label="Votre nom",
        max_length=100,
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
    )
    password = forms.CharField(
        label="Mot de passe",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=password_validation.password_validators_help_text_html,
    )
    password_again = forms.CharField(
        label="Confirmez le mot de passe",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, *args: Any, email: str, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.email = email

    def clean(self) -> dict[str, Any]:
        data = self.cleaned_data
        password = data.get("password")
        if not password:
            return data
        if password != data.get("password_again"):
            self.add_error("password_again", "Les deux mots de passe sont différents.")
        try:
            password_validation.validate_password(
                password, User(email=self.email, name=data.get("name", ""))
            )
        except forms.ValidationError as error:
            self.add_error("password", error)
        return data
