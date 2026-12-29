from typing import Any

from django.db import migrations

from apps.core.legal_changes import change_sentences

CHANGES = (
    (
        (
            "Tes réponses restent environ 12 heures dans une mémoire temporaire du site, sans "
            "ton nom. Personne ne reçoit tes résultats."
        ),
        (
            "Tes réponses restent environ 12 heures dans une mémoire temporaire du site, sans "
            "ton nom. Personne ne reçoit tes résultats.\n"
            "Ton navigateur retient ton dernier choix : niveau, thème et nombre de questions. Il "
            "garde aussi tes progrès, seulement si tu réponds « Oui » à la question du bilan : "
            "le thème, le nombre de réponses justes et à revoir, et la date. Ces informations "
            "restent sur ton appareil, le site ne les reçoit pas. Sur un ordinateur partagé, "
            "réponds « Non ». Tu peux tout voir et tout effacer sur la page « Mes préférences »."
        ),
    ),
    (
        (
            "Le troisième protège les formulaires, pendant un an.\n"
            "Le quatrième reconnaît le navigateur après une connexion à un compte, pendant un "
            "an. Il sert à prévenir d'une connexion inhabituelle et à empêcher qu'une autre "
            "personne bloque le compte."
        ),
        (
            "Le troisième protège les formulaires, pendant 7 jours.\n"
            "Le quatrième reconnaît le navigateur après une connexion à un compte, pendant 180 "
            "jours. Il sert à prévenir d'une connexion inhabituelle et à empêcher qu'une autre "
            "personne bloque le compte."
        ),
    ),
    (
        (
            "Les réglages du son restent dans le navigateur de l'enseignant. Le site ne les "
            "reçoit pas."
        ),
        (
            "Le reste est dans la mémoire du navigateur : le dernier choix, les progrès et les "
            "réglages du son. Le site ne le reçoit pas. Après 90 jours sans visite, tout est "
            "effacé à la visite suivante. Le tableau à la fin de cette page donne la liste "
            "exacte."
        ),
    ),
)


def change(apps: Any, schema_editor: Any) -> None:
    change_sentences(apps, "privacy_policy", CHANGES)


class Migration(migrations.Migration):
    dependencies = [("core", "0013_games_in_the_community_rules_default")]

    operations = [migrations.RunPython(change, migrations.RunPython.noop)]
