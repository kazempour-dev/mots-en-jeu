from typing import Any, ClassVar

from django import forms
from django.forms.renderers import TemplatesSetting

from apps.core.models import BlockedWord, SiteSettings
from apps.core.selectors import list_blocked_words


class FormRenderer(TemplatesSetting):
    form_template_name = "components/form.html"
    field_template_name = "components/field.html"


class HttpsURLField(forms.URLField):
    """Django still adds « http:// » to an address written without it, and warns about it."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(assume_scheme="https", **kwargs)


class SectionForm(forms.ModelForm):
    """One page of the site settings."""

    title: ClassVar[str]
    summary: ClassVar[str]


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
        label="Mots interdits dans les noms de joueur",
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


# The end of the address of each page, in the order of the list.
SECTIONS: dict[str, type[SectionForm]] = {
    "identite": IdentityForm,
    "services": ServicesForm,
    "textes": LegalTextsForm,
    "jeu": GameSettingsForm,
}
