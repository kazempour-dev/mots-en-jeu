from typing import Any

from django.db import migrations

TOPICS = [
    "Argumentation", "Collocations", "Connecteurs avancés", "Inversion et mise en relief",
    "Nuances et registres", "Propositions participiales", "Sens implicite",
]  # fmt: skip


def add_topics(apps: Any, schema_editor: Any) -> None:
    topics = apps.get_model("questions", "Topic").objects
    for name in TOPICS:
        # An administrator may already have written one of them.
        if not topics.filter(name__iexact=name).exists():
            topics.create(name=name)


class Migration(migrations.Migration):
    dependencies = [("questions", "0008_topics_of_level_b2")]

    operations = [migrations.RunPython(add_topics, migrations.RunPython.noop)]
