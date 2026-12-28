from django.db import migrations

TOPICS = [
    "Adjectifs", "Articles", "Comparaison", "Conditionnel", "Connecteurs",
    "Discours rapporté", "Environnement", "Être et avoir", "Famille", "Futur",
    "Hypothèse avec si", "Imparfait", "Lieux et prépositions", "Logement", "Négation",
    "Nombres et heure", "Nourriture", "Passé composé", "Plus-que-parfait", "Possessifs",
    "Présent", "Pronoms compléments", "Pronoms relatifs", "Quantités", "Questions",
    "Santé", "Subjonctif", "Travail", "Voix passive", "Voyages et transports",
]  # fmt: skip


def create_references(apps, schema_editor):
    topic_model = apps.get_model("questions", "Topic")
    topic_model.objects.bulk_create([topic_model(name=name) for name in TOPICS])
    apps.get_model("questions", "Source").objects.create(
        name="Création originale",
        is_original=True,
        default_licence="Contenu original du site",
        default_attribution="Questions créées avec l'aide d'une IA (Claude)",
    )


class Migration(migrations.Migration):
    dependencies = [("questions", "0001_initial")]

    operations = [migrations.RunPython(create_references, migrations.RunPython.noop)]
