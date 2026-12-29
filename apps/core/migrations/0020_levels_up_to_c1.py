from typing import Any

from django.db import migrations

from apps.core.legal_changes import change_sentences

CHANGES = (
    (
        (
            "Le site propose des exercices de français pour les niveaux A1, A2 et B1. Il ne "
            "délivre aucun diplôme ni certificat. Les auteurs et les licences sont indiqués sur "
            "la page « Sources et licences »."
        ),
        (
            "Le site propose des exercices de français du niveau A1 au niveau C1. Il ne délivre "
            "aucun diplôme ni certificat. Les auteurs et les licences sont indiqués sur la page "
            "« Sources et licences »."
        ),
    ),
)


def change(apps: Any, schema_editor: Any) -> None:
    change_sentences(apps, "legal_notice", CHANGES)


class Migration(migrations.Migration):
    dependencies = [("core", "0019_app_switch")]

    operations = [migrations.RunPython(change, migrations.RunPython.noop)]
