from datetime import timedelta
from typing import Any

from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import connection
from django.utils import timezone

from apps.games.services.privacy import anonymise_old_games

COPY_NAME = "backup_copy"


class Command(BaseCommand):
    help = (
        "Used by scripts/backup.sh, on a copy of the database: forget every name whose "
        "retention period ends while the backup still exists."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--days", type=int, required=True, help="How long the backup is kept")

    def handle(self, *args: Any, **options: Any) -> None:
        name = connection.settings_dict["NAME"]
        if name != COPY_NAME:
            raise CommandError(f"Refused: this is not a copy, but the database {name}.")
        # One more day: old backups are deleted once a day, by the next one.
        end = timezone.now() + timedelta(days=options["days"] + 1)
        count = anonymise_old_games(now=end)
        # Practice answers and sign-ins, useless after a few hours.
        Session.objects.all().delete()
        self.stdout.write(f"Games anonymised in the backup only: {count}")
