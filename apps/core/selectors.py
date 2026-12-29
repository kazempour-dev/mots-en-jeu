import time

from django.conf import settings

from apps.core.legal_defaults import LEGAL_NOTICE, PRIVACY_POLICY
from apps.core.models import SITE_NAME_TO_CHANGE, BlockedWord, SiteSettings
from apps.core.question_count import CountLimits

TO_COMPLETE = "[À compléter"
CONTACT_PLACE = "{contact}"
# When the settings shown on every page were read, and the settings themselves.
_displayed: tuple[float, SiteSettings] | None = None


def get_site_settings() -> SiteSettings:
    site_settings, _ = SiteSettings.objects.get_or_create(
        pk=SiteSettings.SINGLETON_PK,
        defaults={"legal_notice": LEGAL_NOTICE, "privacy_policy": PRIVACY_POLICY},
    )
    return site_settings


def practice_limits() -> CountLimits:
    site = get_site_settings()
    return CountLimits(site.practice_min_questions, site.practice_max_questions)


def quiz_limits() -> CountLimits:
    """An automatic quiz is made for a game, so it starts at the same minimum."""
    site = get_site_settings()
    return CountLimits(site.game_min_questions, site.quiz_max_questions)


def game_limits() -> CountLimits:
    site = get_site_settings()
    return CountLimits(site.game_min_questions, site.game_max_questions)


def get_displayed_settings() -> SiteSettings:
    """For the header and footer of every page: they may be a second old in production.

    A class that joins together opens a hundred pages in a few seconds.
    """
    global _displayed
    now = time.monotonic()
    if _displayed is None or now - _displayed[0] >= settings.DISPLAYED_SETTINGS_SECONDS:
        _displayed = (now, get_site_settings())
    return _displayed[1]


def fill_legal_text(text: str, site: SiteSettings) -> str:
    """Put the settings in their place, so that a page never contradicts them."""
    host = site.host_name or f"{TO_COMPLETE} : nom de l'hébergeur]"
    address = site.host_address or f"{TO_COMPLETE} : adresse de l'hébergeur]"
    country = site.server_country or f"{TO_COMPLETE} : pays du serveur]"
    mail_service = site.mail_service_name or f"{TO_COMPLETE} : nom du service d'e-mail]"
    mail_country = site.mail_service_country or f"{TO_COMPLETE} : pays du service d'e-mail]"
    values = {
        "{jours}": str(site.nickname_retention_days),
        "{responsable}": site.responsible_name or f"{TO_COMPLETE} : nom du responsable du site]",
        CONTACT_PLACE: site.contact_email or f"{TO_COMPLETE} : adresse e-mail publique]",
        "{hebergeur}": f"{host}\n{address}\nPays où se trouve le serveur : {country}",
        "{serveur}": f"Hébergeur : {host}. Pays où se trouve le serveur : {country}.",
        "{service_email}": f"{mail_service} ({mail_country})",
    }
    for word, value in values.items():
        text = text.replace(word, value)
    return text


def find_missing_information(site: SiteSettings) -> dict[str, list[str]]:
    """What to complete before the site opens, for each section of the settings."""

    def empty(*names: str) -> list[str]:
        labels = {field.name: str(field.verbose_name) for field in SiteSettings._meta.fields}
        return [labels[name] for name in names if not getattr(site, name)]

    missing = {
        "identite": empty("responsible_name", "contact_email"),
        "services": empty(
            "host_name",
            "host_address",
            "server_country",
            "mail_service_name",
            "mail_service_country",
        ),
        "textes": empty("legal_notice", "privacy_policy"),
    }
    if site.site_name == SITE_NAME_TO_CHANGE:
        missing["identite"].insert(0, "nom du site")
    if TO_COMPLETE in site.legal_notice + site.privacy_policy:
        missing["textes"].append("passages « [À compléter] » dans les textes")
    if not site.legal_texts_reviewed:
        missing["textes"].append("relecture par une personne compétente")
    # Nothing prevents a trial with closed registrations, so this is only asked before opening.
    if site.registration_is_open and not site.community_texts_reviewed:
        missing["communaute"] = ["relecture des règles"]
    return missing


def list_blocked_words() -> list[str]:
    return list(BlockedWord.objects.values_list("word", flat=True))
