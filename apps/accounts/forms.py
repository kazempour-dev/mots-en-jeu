from typing import Any

from django import forms
from django.conf import settings
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm
from django.core import signing

from apps.accounts.domain.public_names import MAX_LENGTH
from apps.accounts.emails import background_sender
from apps.accounts.models import Invitation, TwoStepMethod, User, normalize_email
from apps.accounts.registration import check_address, check_public_name
from apps.core.errors import BusinessError
from apps.core.selectors import get_site_settings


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
        background_sender.submit(super().send_mail, *args, **kwargs)


class InvitationForm(forms.ModelForm):
    class Meta:
        model = Invitation
        fields = ["email", "role"]

    def __init__(self, *args: Any, invited_by: User, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if not invited_by.is_owner:
            # Only the owner chooses administrators.
            del self.fields["role"]

    def clean_email(self) -> str:
        return normalize_email(self.cleaned_data["email"])


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["name"]
        widgets = {"name": forms.TextInput(attrs={"autocomplete": "name"})}


class NewPasswordForm(forms.Form):
    """A password typed twice. Subclasses add who the account belongs to."""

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

    def future_user(self) -> User:
        """Used to refuse a password that looks like the name or the address."""
        raise NotImplementedError

    def clean(self) -> dict[str, Any]:
        data = self.cleaned_data
        password = data.get("password")
        if not password:
            return data
        if password != data.get("password_again"):
            self.add_error("password_again", "Les deux mots de passe sont différents.")
        try:
            password_validation.validate_password(password, self.future_user())
        except forms.ValidationError as error:
            self.add_error("password", error)
        return data


class AcceptInvitationForm(NewPasswordForm):
    name = forms.CharField(
        label="Votre nom",
        max_length=100,
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
    )
    field_order = ["name"]

    def __init__(self, *args: Any, email: str, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.email = email

    def future_user(self) -> User:
        return User(email=self.email, name=self.cleaned_data.get("name", ""))


class PublicNameField(forms.CharField):
    # Set by a form about an existing account, which may keep its own name.
    user: User | None = None

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(
            label="Nom public",
            max_length=MAX_LENGTH,
            help_text="Un prénom ou un pseudonyme. Tout le monde le voit. "
            "N'écrivez pas votre nom de famille.",
            widget=forms.TextInput(attrs={"autocomplete": "nickname"}),
            **kwargs,
        )

    def clean(self, value: Any) -> str:
        try:
            return check_public_name(super().clean(value), user=self.user)
        except BusinessError as error:
            raise forms.ValidationError(str(error)) from None


class RulesField(forms.BooleanField):
    """The page puts the link to the rules just above."""

    def __init__(self) -> None:
        super().__init__(
            label="J'ai lu les règles de la communauté et je les accepte.",
            error_messages={"required": "Lisez les règles, puis cochez cette case."},
        )


class RegistrationForm(NewPasswordForm):
    # Faster than a person who reads the page.
    MIN_SECONDS = 4
    MAX_SECONDS = 12 * 60 * 60

    public_name = PublicNameField()
    email = forms.EmailField(
        label="Adresse e-mail",
        max_length=254,
        help_text="Elle n'est jamais publique. Un lien de confirmation y est envoyé.",
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    age = forms.BooleanField(
        label="J'ai 16 ans ou plus.",
        error_messages={"required": "Il faut avoir 16 ans ou plus pour ouvrir un compte."},
    )
    rules = RulesField()
    # Hidden with CSS. Programs that fill every field give themselves away.
    website = forms.CharField(
        label="Laissez ce champ vide",
        required=False,
        widget=forms.TextInput(attrs={"autocomplete": "off", "tabindex": "-1"}),
    )
    opened_at = forms.CharField(required=False, widget=forms.HiddenInput)
    field_order = ["public_name", "email", "password", "password_again", "age", "rules"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.initial["opened_at"] = signing.dumps("register", salt=self.SALT)

    SALT = "apps.accounts.registration"

    @property
    def is_trapped(self) -> bool:
        return bool(self.data.get("website"))

    @property
    def visible(self) -> list[forms.BoundField]:
        return [field for field in self if field.name not in ("website", "opened_at")]

    def future_user(self) -> User:
        data = self.cleaned_data
        return User(email=data.get("email", ""), name=data.get("public_name", ""))

    def clean_email(self) -> str:
        try:
            return check_address(self.cleaned_data["email"])
        except BusinessError as error:
            raise forms.ValidationError(str(error)) from None

    def clean(self) -> dict[str, Any]:
        data = super().clean()
        stamp = data.get("opened_at", "")
        try:
            signing.loads(stamp, salt=self.SALT, max_age=self.MAX_SECONDS)
        except signing.BadSignature:
            self.add_error(None, "Cette page est restée ouverte trop longtemps. Rechargez-la.")
            return data
        try:
            signing.loads(stamp, salt=self.SALT, max_age=self.MIN_SECONDS)
        except signing.SignatureExpired:
            return data
        self.add_error(None, "C'était très rapide ! Attendez quelques secondes, puis réessayez.")
        return data


class CodeForm(forms.Form):
    code = forms.CharField(
        label="Code",
        max_length=40,
        widget=forms.TextInput(
            attrs={"autocomplete": "one-time-code", "autofocus": True, "spellcheck": "false"}
        ),
    )


class LoginCodeForm(CodeForm):
    """The second step of a login."""

    remember = forms.BooleanField(
        label="Se souvenir de cet appareil pendant 30 jours",
        required=False,
        help_text="Ne cochez pas cette case sur un ordinateur partagé, par exemple à l'école.",
    )

    def __init__(self, *args: Any, may_remember: bool, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if not may_remember:
            del self.fields["remember"]


class PasswordForm(forms.Form):
    """Asks again for the password before a change that protects the account."""

    password = forms.CharField(
        label="Votre mot de passe",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def __init__(self, *args: Any, user: User | None, **kwargs: Any) -> None:
        """Without a user, the caller checks the password."""
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password(self) -> str:
        password: str = self.cleaned_data["password"]
        if self.user and not self.user.check_password(password):
            raise forms.ValidationError("Ce mot de passe n'est pas juste.")
        return password


class TeacherRequestForm(forms.Form):
    school = forms.CharField(
        label="Nom de votre école",
        max_length=100,
        help_text="Avec la ville, par exemple « École Test, Genève ».",
        widget=forms.TextInput(attrs={"autocomplete": "organization"}),
    )


class TwoStepMethodForm(PasswordForm):
    """Before the second step is set up. Administrators have no choice of method."""

    method = forms.ChoiceField(
        label="Méthode",
        choices=TwoStepMethod,
        initial=TwoStepMethod.APP,
        widget=forms.RadioSelect,
        error_messages={"required": "Choisissez une méthode."},
    )
    field_order = ["method", "password"]

    def __init__(self, *args: Any, user: User, **kwargs: Any) -> None:
        super().__init__(*args, user=user, **kwargs)
        if user.is_admin:
            del self.fields["method"]


class ChangeEmailForm(PasswordForm):
    email = forms.EmailField(
        label="Nouvelle adresse e-mail",
        max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    field_order = ["email", "password"]
