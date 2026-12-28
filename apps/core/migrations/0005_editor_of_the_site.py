from django.db import migrations

FORMER_SECTIONS = """\
## Responsable du site
{responsable}

## Conception et développement
HOSSEIN KAZEMPOUR
"""
NEW_SECTION = """\
## Éditeur et responsable du site
{responsable}
Conception et développement : Hossein Kazempour
{contact}
"""
FORMER_NAME = "HOSSEIN KAZEMPOUR"


def name_the_editor(apps, schema_editor):
    for site in apps.get_model("core", "SiteSettings").objects.all():
        site.legal_notice = site.legal_notice.replace(FORMER_SECTIONS, NEW_SECTION)
        # Only the original site: its school has accepted the texts. Another school decides alone.
        if site.responsible_name == FORMER_NAME:
            site.responsible_name = "Hossein Kazempour, Genève"
            site.legal_texts_reviewed = True
        site.save()


class Migration(migrations.Migration):
    dependencies = [("core", "0004_no_more_avatars")]

    operations = [migrations.RunPython(name_the_editor, migrations.RunPython.noop)]
