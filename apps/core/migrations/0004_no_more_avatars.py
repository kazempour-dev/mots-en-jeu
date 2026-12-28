from django.db import migrations

# Only these exact words are removed. Everything else that an administrator wrote stays.
FORMER_WORDS = {
    ", ton avatar, ton équipe": ", ton équipe",
    " et ton avatar au grand écran": " au grand écran",
}


def forget_the_avatars(apps, schema_editor):
    for site in apps.get_model("core", "SiteSettings").objects.all():
        for former, new in FORMER_WORDS.items():
            site.privacy_policy = site.privacy_policy.replace(former, new)
        site.save(update_fields=["privacy_policy"])


class Migration(migrations.Migration):
    dependencies = [("core", "0003_hosting_and_source_code")]

    operations = [migrations.RunPython(forget_the_avatars, migrations.RunPython.noop)]
