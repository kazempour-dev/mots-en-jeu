from typing import Any

from django.db import migrations

from apps.core.legal_changes import change_sentences

CHANGES = (
    (
        (
            "Le reste est dans la mémoire du navigateur : le dernier choix, les progrès, les "
            "choix pour l'apparence (claire ou sombre) et pour les animations, et les réglages "
            "du son. Le site ne le reçoit pas. Après 90 jours sans visite, tout est effacé à la "
            "visite suivante. Le tableau à la fin de cette page donne la liste exacte."
        ),
        (
            "Le reste est dans la mémoire du navigateur : le dernier choix, les progrès, les "
            "choix pour l'apparence (claire ou sombre) et pour les animations, ton refus "
            "d'installer l'application, et les réglages du son. Le site ne le reçoit pas. Après "
            "90 jours sans visite, tout est effacé à la visite suivante. Le navigateur garde "
            "aussi des fichiers du site (styles, police, icônes) et une page « Pas de connexion "
            "», pour l'application. Ils ne contiennent rien sur toi. Le tableau à la fin de "
            "cette page donne la liste exacte."
        ),
    ),
)


def change(apps: Any, schema_editor: Any) -> None:
    change_sentences(apps, "privacy_policy", CHANGES)


class Migration(migrations.Migration):
    dependencies = [("core", "0017_dark_mode_in_the_privacy_text")]

    operations = [migrations.RunPython(change, migrations.RunPython.noop)]
