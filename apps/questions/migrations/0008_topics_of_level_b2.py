from typing import Any

from django.db import migrations

TOPICS = [
    "Cause et conséquence", "Concordance des temps", "Conditionnel passé", "Démarches et société",
    "Expressions imagées", "Gérondif et participe présent", "Médias", "Nominalisation",
    "Opposition et concession", "Relatifs composés", "Subjonctif ou indicatif",
    "Verbes et prépositions",
]  # fmt: skip


def add_topics(apps: Any, schema_editor: Any) -> None:
    topics = apps.get_model("questions", "Topic").objects
    for name in TOPICS:
        # An administrator may already have written one of them.
        if not topics.filter(name__iexact=name).exists():
            topics.create(name=name)


class Migration(migrations.Migration):
    dependencies = [("questions", "0007_levels_b2_and_c1")]

    operations = [migrations.RunPython(add_topics, migrations.RunPython.noop)]
