from typing import Any

from django.db import migrations

from apps.core.legal_changes import change_sentences

CHANGES = (
    (
        ("Plusieurs comptes pour une même personne, les faux votes et les faux signalements.\n"),
        (
            "Plusieurs comptes pour une même personne, les faux votes et les faux signalements.\n"
            "\n"
            "## Quand vous animez une partie\n"
            "Choisissez un titre correct et respectez les joueurs. Ne demandez pas leur nom de "
            "famille. Retirez un joueur dont le nom ne convient pas.\n"
            "Un joueur peut signaler la partie. Un administrateur peut l'arrêter.\n"
        ),
    ),
)


def change(apps: Any, schema_editor: Any) -> None:
    change_sentences(apps, "community_rules", CHANGES)


class Migration(migrations.Migration):
    dependencies = [("core", "0011_member_games_in_the_privacy_text")]

    operations = [migrations.RunPython(change, migrations.RunPython.noop)]
