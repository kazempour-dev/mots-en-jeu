import re
from typing import Any, ClassVar

from django import forms
from django.forms.renderers import TemplatesSetting

from apps.core.models import BlockedWord, SiteSettings
from apps.core.question_count import DEFAULT_COUNT, CountChoice, CountLimits
from apps.core.school_domains import PUBLIC_SERVICES
from apps.core.selectors import list_blocked_words

SITE_NAME = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}")


class FormRenderer(TemplatesSetting):
    form_template_name = "components/form.html"
    field_template_name = "components/field.html"


class HttpsURLField(forms.URLField):
    """Django still adds « http:// » to an address written without it, and warns about it."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(assume_scheme="https", **kwargs)


class QuestionCountField(forms.IntegerField):
    """Any whole number within the limits of the site."""

    def __init__(self, limits: CountLimits, **kwargs: Any) -> None:
        refusal = dict.fromkeys(("required", "invalid", "max_value", "min_value"), limits.sentence)
        super().__init__(
            label="Nombre de questions",
            initial=DEFAULT_COUNT,
            min_value=1,
            max_value=limits.maximum,
            error_messages=refusal,
            **kwargs,
        )
        self.limits = limits


def draw_count(form: forms.Form, name: str, *, available: int, seconds: int) -> CountChoice:
    """The control for a form that is not sent yet, or that was refused."""
    field = form.fields[name]
    assert isinstance(field, QuestionCountField)  # noqa: S101 - for the types only
    value = form[name].value()
    errors = form.errors.get(name)
    return CountChoice(
        name=name,
        value="" if value is None else str(value),
        limits=field.limits,
        available=available,
        seconds=seconds,
        error=str(errors[0]) if errors else "",
    )


class SectionForm(forms.ModelForm):
    """One page of the site settings."""

    title: ClassVar[str]
    summary: ClassVar[str]
    # Fields that administrators see, but cannot change.
    for_owner_only: ClassVar[tuple[str, ...]] = ()

    def __init__(self, *args: Any, is_owner: bool = False, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if not is_owner:
            for name in self.for_owner_only:
                self.fields[name].disabled = True


class IdentityForm(SectionForm):
    title = "Identité et contact"
    summary = "Nom du site, responsable, adresse e-mail publique et lien du code source."

    class Meta:
        model = SiteSettings
        fields = ["site_name", "responsible_name", "contact_email", "source_code_url"]
        field_classes = {"source_code_url": HttpsURLField}


class ServicesForm(SectionForm):
    title = "Hébergeur et e-mail"
    summary = "Entreprises qui font fonctionner le site. Les pages légales les nomment."

    class Meta:
        model = SiteSettings
        fields = [
            "host_name",
            "host_address",
            "server_country",
            "mail_service_name",
            "mail_service_country",
        ]


class LegalTextsForm(SectionForm):
    title = "Textes légaux"
    summary = "Mentions légales et politique de confidentialité."

    class Meta:
        model = SiteSettings
        fields = ["legal_notice", "privacy_policy", "legal_texts_reviewed"]
        widgets = {
            "legal_notice": forms.Textarea(attrs={"rows": 10}),
            "privacy_policy": forms.Textarea(attrs={"rows": 18}),
        }


class GameSettingsForm(SectionForm):
    title = "Jeu et données des élèves"
    summary = "Calcul du score, conservation des noms de joueur et mots interdits."

    blocked_words = forms.CharField(
        label="Mots interdits dans les noms de joueur et les titres de quiz",
        required=False,
        widget=forms.Textarea(attrs={"rows": 6}),
        help_text="Un mot par ligne. Les majuscules ne comptent pas.",
    )

    class Meta:
        model = SiteSettings
        fields = ["weight_base", "weight_speed", "weight_accuracy", "nickname_retention_days"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.initial["blocked_words"] = "\n".join(list_blocked_words())

    def clean_blocked_words(self) -> list[str]:
        lines = self.cleaned_data["blocked_words"].splitlines()
        words = sorted({" ".join(line.split()).lower() for line in lines} - {""})
        max_length = BlockedWord._meta.get_field("word").max_length or 0
        too_long = [word for word in words if len(word) > max_length]
        if too_long:
            raise forms.ValidationError(
                f"Un mot ne peut pas dépasser {max_length} caractères : {too_long[0][:20]}…"
            )
        return words


class QuestionCountForm(SectionForm):
    title = "Nombre de questions"
    summary = "Minimum et maximum pour l'entraînement, les quiz et les parties."
    for_owner_only = (
        "practice_min_questions",
        "practice_max_questions",
        "game_min_questions",
        "game_max_questions",
        "quiz_max_questions",
    )

    class Meta:
        model = SiteSettings
        fields = (
            "practice_min_questions",
            "practice_max_questions",
            "game_min_questions",
            "game_max_questions",
            "quiz_max_questions",
        )


class AppForm(SectionForm):
    title = "Application"
    summary = "Ce que le site garde sur les appareils pour s'ouvrir comme une application."
    for_owner_only = ("app_is_on",)

    class Meta:
        model = SiteSettings
        fields = ("app_is_on",)


class CommunityForm(SectionForm):
    title = "Comptes et communauté"
    summary = "Inscriptions, publications, limites, sites autorisés et règles."
    for_owner_only = ("registration_is_open",)

    class Meta:
        model = SiteSettings
        fields = [
            "registration_is_open",
            "publishing_is_open",
            "items_first_week",
            "items_per_day",
            "allowed_sites",
            "community_rules",
            "community_texts_reviewed",
        ]
        widgets = {
            "allowed_sites": forms.Textarea(attrs={"rows": 8}),
            "community_rules": forms.Textarea(attrs={"rows": 14}),
        }

    def clean_allowed_sites(self) -> str:
        lines = self.cleaned_data["allowed_sites"].lower().split()
        for line in lines:
            if not SITE_NAME.fullmatch(line):
                raise forms.ValidationError(
                    f"« {line[:60]} » n'est pas un nom de site. Exemple : fr.wikipedia.org"
                )
        return "\n".join(dict.fromkeys(lines))


class HostsForm(SectionForm):
    title = "Enseignants et parties des membres"
    summary = "Adresses des écoles acceptées sans demande, et limites des parties des membres."
    for_owner_only = (
        "teacher_domains",
        "member_running_games",
        "member_games_per_day",
        "member_players",
    )

    class Meta:
        model = SiteSettings
        fields = [
            "teacher_domains",
            "member_running_games",
            "member_games_per_day",
            "member_players",
        ]
        widgets = {"teacher_domains": forms.Textarea(attrs={"rows": 6})}

    def clean_teacher_domains(self) -> str:
        lines = [line.removeprefix("@") for line in self.cleaned_data["teacher_domains"].split()]
        lines = [line.lower() for line in lines]
        for line in lines:
            if not SITE_NAME.fullmatch(line):
                raise forms.ValidationError(
                    f"« {line[:60]} » n'est pas un domaine. Exemple : ecole.example"
                )
            if line in PUBLIC_SERVICES:
                raise forms.ValidationError(
                    f"Tout le monde peut ouvrir une adresse chez {line}. Retirez-le."
                )
        return "\n".join(dict.fromkeys(lines))


# The end of the address of each page, in the order of the list.
SECTIONS: dict[str, type[SectionForm]] = {
    "identite": IdentityForm,
    "services": ServicesForm,
    "textes": LegalTextsForm,
    "jeu": GameSettingsForm,
    "communaute": CommunityForm,
    "parties": HostsForm,
    "questions": QuestionCountForm,
    "application": AppForm,
}
