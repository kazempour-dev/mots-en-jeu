"""What a member may host, and how many players fit in a game."""

from django.conf import settings
from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.classrooms.models import Classroom
from apps.core.errors import BusinessError
from apps.core.selectors import get_site_settings
from apps.games.domain.modes import Mode
from apps.games.domain.states import State
from apps.games.models import Game, Player

TEACHER_PLAYERS = 200


def is_busy() -> bool:
    """Whether the server keeps its places for the classes of verified teachers."""
    players = Player.objects.filter(removed_at=None, game__in=running_games())
    return players.count() >= settings.GAME_BUSY_PLAYERS


def running_games() -> QuerySet[Game]:
    return Game.objects.exclude(state=State.FINISHED)


def check_member_game(
    member: User, mode: Mode, classroom: Classroom | None, *, is_test: bool
) -> None:
    """Refuse what only a verified teacher may do, or one game too many."""
    # Two clicks at the same time must not open two games.
    User.objects.select_for_update().get(pk=member.pk)
    site = get_site_settings()
    if not site.member_games_are_open:
        raise BusinessError(
            "Les parties des membres sont arrêtées pour le moment. Réessayez plus tard."
        )
    if mode is Mode.EVALUATION or classroom:
        raise BusinessError("Le mode Évaluation et les classes demandent l'accès enseignant.")
    if is_test:
        return
    if is_busy():
        raise BusinessError("Le site est très utilisé en ce moment. Réessayez dans un instant.")
    own = Game.objects.filter(teacher=member, is_test=False)
    if own.exclude(state=State.FINISHED).count() >= site.member_running_games:
        raise BusinessError("Terminez d'abord votre partie en cours. Elle est dans « Parties ».")
    today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    if own.filter(created_at__gte=today).count() >= site.member_games_per_day:
        raise BusinessError(
            f"Vous avez déjà lancé {site.member_games_per_day} parties aujourd'hui. Revenez demain."
        )


def check_new_player(game: Game, player_count: int) -> None:
    limit = get_site_settings().member_players if game.is_by_member else TEACHER_PLAYERS
    if player_count >= limit:
        raise BusinessError("Cette partie est complète.")
    if game.is_by_member and is_busy():
        raise BusinessError("Le site est très utilisé en ce moment. Réessaie dans un instant.")
