from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.questions.services.updates import update_questions


class Command(BaseCommand):
    help = "Bring a corrected question file to the bank, and keep what was edited there."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("before", type=Path, help="the file that was imported")
        parser.add_argument("after", type=Path, help="the same file, corrected")

    def handle(self, *args: Any, before: Path, after: Path, **options: Any) -> None:
        result = update_questions(before.read_bytes(), after.read_bytes())
        self.stdout.write(f"Updated: {result.updated}. Already right: {result.unchanged}.")
        for title, names in (
            ("Edited on the site, kept", result.kept),
            ("Not in the bank", result.missing),
        ):
            if names:
                self.stdout.write(f"{title}: {', '.join(names)}")
