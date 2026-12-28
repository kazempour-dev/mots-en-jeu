from django.db import migrations


def appoint_owner(apps, schema_editor):
    """A site that already runs gets its first administrator as its owner."""
    users = apps.get_model("accounts", "User").objects
    first = users.filter(role="admin", is_active=True).order_by("created_at", "pk").first()
    if first is not None:
        users.filter(pk=first.pk).update(role="owner")


def remove_owner(apps, schema_editor):
    apps.get_model("accounts", "User").objects.filter(role="owner").update(role="admin")


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_roles_and_two_steps")]

    operations = [migrations.RunPython(appoint_owner, remove_owner)]
