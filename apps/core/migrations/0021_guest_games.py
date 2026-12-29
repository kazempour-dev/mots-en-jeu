from typing import Any

from django.db import migrations, models

from apps.core.legal_changes import change_sentences

CHANGES = (
    (
        "Une partie est animée par un enseignant vérifié ou par un membre du site.",
        "Une partie est animée par un enseignant vérifié, par un membre du site ou par une "
        "personne sans compte.",
    ),
    (
        "et dans les 24 heures après la fin d'une partie animée par un membre.",
        "et dans les 24 heures après la fin d'une partie animée par un membre. Une partie créée "
        "sans compte est effacée en entier dans les 24 heures après sa fin, ou après la décision "
        "d'un administrateur si quelqu'un l'a signalée.",
    ),
    (
        "Un membre voit seulement les résultats de tout le groupe, sans les noms.",
        "Un membre voit seulement les résultats de tout le groupe, sans les noms. Une personne "
        "sans compte voit seulement le grand écran de sa partie.",
    ),
    (
        "Le deuxième sert à l'entraînement et à la connexion aux comptes, pendant 12 heures.",
        "Le deuxième sert à l'entraînement, à animer une partie sans compte et à la connexion "
        "aux comptes, pendant 12 heures.",
    ),
)


def change(apps: Any, schema_editor: Any) -> None:
    change_sentences(apps, "privacy_policy", CHANGES)


class Migration(migrations.Migration):
    dependencies = [("core", "0020_levels_up_to_c1")]

    operations = [
        migrations.AddField(
            model_name="sitesettings",
            name="guest_games_are_open",
            field=models.BooleanField(default=True, editable=False),
        ),
        migrations.RunPython(change, migrations.RunPython.noop),
    ]
