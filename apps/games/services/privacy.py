"""Forget who played, some time after a game."""

from datetime import datetime, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.selectors import get_site_settings
from apps.games.domain.states import State
from apps.games.models import Answer, Game, GameReport, Player
from apps.games.services.hosting import lock_game
from apps.questions.domain.drafts import Kind

# The names of a game hosted by a member. The clock looks every hour.
MEMBER_RETENTION = timedelta(hours=23)
REPORT_RETENTION = timedelta(days=30)


def forget_closed_reports(*, now: datetime) -> None:
    """A comment may name somebody. It is useless once an administrator has decided."""
    GameReport.objects.filter(closed_at__lt=now - REPORT_RETENTION).delete()


def erase_guest_games(*, now: datetime) -> int:
    """Nobody can open the results of these games, so nothing stays."""
    reported = GameReport.objects.filter(closed_at=None).values("game")
    old = Game.objects.filter(
        teacher=None, state=State.FINISHED, finished_at__lt=now - MEMBER_RETENTION
    )
    game_ids = list(old.exclude(pk__in=reported).values_list("pk", flat=True))
    Game.objects.filter(pk__in=game_ids).delete()
    return len(game_ids)


def anonymise_old_games(*, now: datetime) -> int:
    """Return how many games were changed. Scores and success rates are kept."""
    limit = now - timedelta(days=get_site_settings().nickname_retention_days)
    is_due = Q(is_by_member=False, finished_at__lt=limit)
    is_due |= Q(is_by_member=True, finished_at__lt=now - MEMBER_RETENTION)
    due = Game.objects.filter(is_due, state=State.FINISHED, anonymised_at=None)
    game_ids = list(due.values_list("pk", flat=True))
    for game_id in game_ids:
        _anonymise(game_id)
    return len(game_ids)


@transaction.atomic
def _anonymise(game_id: int) -> None:
    game = lock_game(game_id)
    if game.anonymised_at:
        # Another clock was faster.
        return
    players = list(game.players.order_by("joined_at", "pk"))
    for number, player in enumerate(players, start=1):
        player.nickname = f"Joueur {number}"
        # Real keys never start with a space, so a pupil called "Joueur 2" causes no conflict.
        player.nickname_key = f" {number}"
    Player.objects.bulk_update(players, ["nickname", "nickname_key"])
    # A pupil may have typed something personal.
    typed = Answer.objects.filter(
        participation__question__game=game, participation__question__type=Kind.TEXTE
    )
    typed.update(value="")
    game.anonymised_at = timezone.now()
    game.save(update_fields=["anonymised_at"])
