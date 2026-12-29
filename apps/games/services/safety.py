"""Reports of players, and how an administrator stops games."""

from django.conf import settings
from django.db import transaction
from django.db.models import QuerySet
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from apps.accounts.emails import send_in_background
from apps.accounts.models import ADMIN_ROLES, Role, User
from apps.core.errors import BusinessError
from apps.core.models import SiteSettings
from apps.core.selectors import get_site_settings
from apps.games.models import Game, GameReport, Player
from apps.games.services.hosting import end_game
from apps.games.services.limits import running_games, running_guest_games
from apps.questions.models import Question
from apps.quizzes.models import Quiz


def report_game(player: Player, *, reason: str, comment: str) -> None:
    """Warn the administrators, once for each player. The first report sends a message."""
    if player.game.is_test:
        raise BusinessError("Cette partie est un essai.")
    with transaction.atomic():
        Game.objects.select_for_update(no_key=True).get(pk=player.game_id)
        is_first = not GameReport.objects.filter(game=player.game_id, closed_at=None).exists()
        _, is_new = GameReport.objects.get_or_create(
            game=player.game, player=player, defaults={"reason": reason, "comment": comment}
        )
    if not is_new:
        raise BusinessError("Tu as déjà signalé cette partie. Merci.")
    if is_first:
        _warn_administrators(player.game)


def open_reports() -> QuerySet[GameReport]:
    return GameReport.objects.filter(closed_at=None).select_related("game__teacher")


def close_reports(game_id: int) -> None:
    GameReport.objects.filter(game=game_id, closed_at=None).update(closed_at=timezone.now())


def end_games_of(user: User) -> int:
    """For an account that is blocked or closed."""
    return _end(running_games().filter(teacher=user))


def set_member_games(*, are_open: bool, by: User) -> int:
    """The switch of the owner. Closing also ends the games that members are hosting."""
    if not by.is_owner:
        raise BusinessError("Seul le propriétaire du site change ce réglage.")
    SiteSettings.objects.filter(pk=get_site_settings().pk).update(member_games_are_open=are_open)
    return 0 if are_open else _end(running_games().filter(is_by_member=True, teacher__isnull=False))


def set_guest_games(*, are_open: bool, by: User) -> int:
    """The same switch for the games created without an account."""
    if not by.is_owner:
        raise BusinessError("Seul le propriétaire du site change ce réglage.")
    SiteSettings.objects.filter(pk=get_site_settings().pk).update(guest_games_are_open=are_open)
    return 0 if are_open else _end(running_guest_games())


@transaction.atomic
def forget_member(user: User) -> None:
    """Delete what a member made for themselves. The community keeps its history."""
    if user.role != Role.CONTRIBUTOR:
        raise BusinessError("Ce compte a peut-être des classes : gardez ses parties.")
    end_games_of(user)
    Game.objects.filter(teacher=user).delete()
    Quiz.objects.filter(owner=user).delete()
    # Somebody else may play a shared copy, for example after a change of role.
    Question.objects.filter(owner=user, quiz_items=None).delete()


def _end(games: QuerySet[Game]) -> int:
    return sum(end_game(pk) for pk in list(games.values_list("pk", flat=True)))


def _warn_administrators(game: Game) -> None:
    site_name = get_site_settings().site_name
    context = {
        "game": game,
        "site_name": site_name,
        "link": settings.PUBLIC_BASE_URL + reverse("games:moderation"),
    }
    message = render_to_string("games/emails/report.txt", context)
    administrators = User.objects.filter(role__in=ADMIN_ROLES, is_active=True)
    for email in administrators.values_list("email", flat=True):
        send_in_background(
            subject=f"{site_name} : un joueur signale une partie",
            message=message,
            recipient=email,
        )
