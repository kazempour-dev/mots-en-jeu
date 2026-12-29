"""Closes questions on time and moves automatic games on, whatever happens to the browsers.

Several clocks may run at once: closing a question locks the game and checks it again.
"""

import logging
import time

from django.core.management import call_command
from django.db import DatabaseError, connection
from django.db.models import QuerySet
from django.utils import timezone
from redis.exceptions import RedisError

from apps.accounts.registration import forget_unconfirmed
from apps.games.models import Game, GameQuestion
from apps.games.services.hosting import (
    NETWORK_GRACE,
    announce_question,
    close_if_due,
    close_if_everyone_answered,
    end_idle_games,
    move_on_if_due,
)
from apps.games.services.privacy import (
    anonymise_old_games,
    erase_guest_games,
    forget_closed_reports,
)
from apps.questions.services.imports import erase_expired_previews

logger = logging.getLogger(__name__)

TICK_SECONDS = 0.1
EARLY_CLOSING_SECONDS = 0.2
IDLE_CHECK_SECONDS = 60.0
CLEANING_SECONDS = 60.0 * 60.0
RECOVERY_SECONDS = 2.0


def announce_questions() -> None:
    now = timezone.now()
    waiting = _open_questions().filter(announced_at=None, opened_at__lte=now)
    for question_id in waiting.values_list("pk", flat=True):
        announce_question(question_id, now=now)


def close_due_questions() -> None:
    now = timezone.now()
    due = _open_questions().filter(deadline__lte=now - NETWORK_GRACE)
    for game_id, position in due.values_list("game_id", "position"):
        close_if_due(game_id, position, now=now)


def close_completed_questions() -> None:
    """Close as soon as nobody is missing: everyone has answered, or has left for good."""
    for game_id, position in _open_questions().values_list("game_id", "position"):
        close_if_everyone_answered(game_id, position)


def move_games_on() -> None:
    now = timezone.now()
    for game_id in Game.objects.filter(next_at__lte=now).values_list("pk", flat=True):
        move_on_if_due(game_id, now=now)


def forget_old_data() -> None:
    erase_guest_games(now=timezone.now())
    anonymise_old_games(now=timezone.now())
    forget_closed_reports(now=timezone.now())
    erase_expired_previews()
    forget_unconfirmed()
    call_command("clearsessions")


def run_forever() -> None:
    next_early = next_idle = next_cleaning = 0.0
    while True:
        now = time.monotonic()
        try:
            announce_questions()
            close_due_questions()
            move_games_on()
            if now >= next_early:
                close_completed_questions()
                next_early = now + EARLY_CLOSING_SECONDS
            if now >= next_idle:
                end_idle_games(now=timezone.now())
                next_idle = now + IDLE_CHECK_SECONDS
            if now >= next_cleaning:
                forget_old_data()
                next_cleaning = now + CLEANING_SECONDS
        except (DatabaseError, RedisError, OSError):
            # The database or Redis is restarting. Deadlines are saved, so nothing is lost.
            logger.exception("The game clock will retry")
            connection.close()
            time.sleep(RECOVERY_SECONDS)
        time.sleep(TICK_SECONDS)


def _open_questions() -> QuerySet[GameQuestion]:
    return GameQuestion.objects.filter(closed_at=None, deadline__isnull=False)
