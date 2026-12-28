from typing import Any

from django.core.management.base import BaseCommand

from apps.games.clock import run_forever


class Command(BaseCommand):
    help = "Close the questions of live games on time. Runs until it is stopped."

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write("The game clock is running.")
        run_forever()
