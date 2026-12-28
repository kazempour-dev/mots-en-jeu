from django.db import migrations
from django.db.models import Q


def share_site_files(apps, schema_editor):
    """The files of the site and of its administrators stay available to every teacher."""
    of_the_site = Q(uploaded_by=None) | Q(uploaded_by__role__in=["admin", "owner"])
    apps.get_model("questions", "MediaFile").objects.filter(of_the_site).update(is_shared=True)


class Migration(migrations.Migration):
    dependencies = [
        ("questions", "0005_collections_and_private_files"),
        ("accounts", "0003_first_owner"),
    ]

    operations = [migrations.RunPython(share_site_files, migrations.RunPython.noop)]
