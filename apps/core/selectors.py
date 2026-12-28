from apps.core.legal_defaults import LEGAL_NOTICE, PRIVACY_POLICY
from apps.core.models import SITE_NAME_TO_CHANGE, BlockedWord, SiteSettings

TO_COMPLETE = "[À compléter"
CONTACT_PLACE = "{contact}"


def get_site_settings() -> SiteSettings:
    site_settings, _ = SiteSettings.objects.get_or_create(
        pk=SiteSettings.SINGLETON_PK,
        defaults={"legal_notice": LEGAL_NOTICE, "privacy_policy": PRIVACY_POLICY},
    )
    return site_settings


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
    return missing


def list_blocked_words() -> list[str]:
    return list(BlockedWord.objects.values_list("word", flat=True))
