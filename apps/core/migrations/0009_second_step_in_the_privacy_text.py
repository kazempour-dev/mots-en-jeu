from typing import Any

from django.db import migrations

from apps.core.legal_changes import change_sentences

CHANGES = (
    (
        (
            "L'adresse e-mail, un mot de passe protégé, la date d'inscription et la date de la "
            "dernière connexion. Avec la connexion en deux étapes : une clé pour vérifier les "
            "codes, et des codes de secours protégés."
        ),
        (
            "L'adresse e-mail, un mot de passe protégé, la date d'inscription et la date de la "
            "dernière connexion. Avec la connexion en deux étapes : la méthode choisie, une clé "
            "pour vérifier les codes de l'application ou un code envoyé par e-mail, et des codes "
            "de secours protégés. Un code envoyé par e-mail est valable 10 minutes.\n"
            "Avec « Se souvenir de cet appareil » : le nom du navigateur et de l'appareil, par "
            "exemple « Firefox sur Windows », et la date de la dernière utilisation, pendant 30 "
            "jours."
        ),
    ),
    (
        (
            "Les e-mails du site (invitation, confirmation du compte, nouveau mot de passe, "
            "changement d'adresse et alerte de sécurité) passent par ce service : {service_email}"
        ),
        (
            "Les e-mails du site (invitation, confirmation du compte, code de connexion, nouveau "
            "mot de passe, changement d'adresse et alerte de sécurité) passent par ce service : "
            "{service_email}"
        ),
    ),
    (
        ("Le site utilise seulement quatre cookies nécessaires."),
        ("Le site utilise seulement cinq cookies nécessaires."),
    ),
    (
        (
            "Le quatrième reconnaît le navigateur après une connexion à un compte, pendant un "
            "an. Il sert à prévenir d'une connexion inhabituelle et à empêcher qu'une autre "
            "personne bloque le compte."
        ),
        (
            "Le quatrième reconnaît le navigateur après une connexion à un compte, pendant un "
            "an. Il sert à prévenir d'une connexion inhabituelle et à empêcher qu'une autre "
            "personne bloque le compte.\n"
            "Le cinquième existe seulement si tu coches « Se souvenir de cet appareil » à la "
            "connexion. Il évite de demander un code sur cet appareil, pendant 30 jours."
        ),
    ),
)


def change(apps: Any, schema_editor: Any) -> None:
    change_sentences(apps, "privacy_policy", CHANGES)


class Migration(migrations.Migration):
    dependencies = [("core", "0008_one_privacy_text")]

    operations = [migrations.RunPython(change, migrations.RunPython.noop)]
