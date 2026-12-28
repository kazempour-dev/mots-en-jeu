from typing import Any

from django.core.management.base import BaseCommand

from apps.questions.services.pictures import load_pictures


class Command(BaseCommand):
    help = "Add the pictures of the site to the media library. Safe to run again."

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(f"Pictures added: {load_pictures()}")
