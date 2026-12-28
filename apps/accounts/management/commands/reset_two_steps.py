from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.accounts.models import User, normalize_email
from apps.accounts.two_steps import reset


class Command(BaseCommand):
    help = "Let somebody in again who lost both the phone and the recovery codes."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("email")

    def handle(self, *args: Any, email: str, **options: Any) -> None:
        user = User.objects.filter(email=normalize_email(email)).first()
        if user is None:
            raise CommandError("No account has this address.")
        reset(user.pk)
        self.stdout.write("Done. The password is enough for the next login.")
