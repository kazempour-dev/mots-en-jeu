from typing import Any

from django.db import migrations

from apps.core.legal_changes import change_sentences

CHANGES = (
    (
        (
            "Le reste est dans la mémoire du navigateur : le dernier choix, les progrès, le "
            "choix pour les animations et les réglages du son. Le site ne le reçoit pas. Après "
            "90 jours sans visite, tout est effacé à la visite suivante. Le tableau à la fin de "
            "cette page donne la liste exacte."
        ),
        (
            "Le reste est dans la mémoire du navigateur : le dernier choix, les progrès, les "
            "choix pour l'apparence (claire ou sombre) et pour les animations, et les réglages "
            "du son. Le site ne le reçoit pas. Après 90 jours sans visite, tout est effacé à la "
            "visite suivante. Le tableau à la fin de cette page donne la liste exacte."
        ),
    ),
)


def change(apps: Any, schema_editor: Any) -> None:
    change_sentences(apps, "privacy_policy", CHANGES)


class Migration(migrations.Migration):
    dependencies = [("core", "0016_question_count_limits")]

    operations = [migrations.RunPython(change, migrations.RunPython.noop)]
