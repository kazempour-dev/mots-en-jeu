"""What students do: join, answer, say whether they understood, report an error."""

from datetime import datetime, timedelta
from random import SystemRandom

from django.db import IntegrityError, connection, transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.core.selectors import list_blocked_words
from apps.games import broadcast
from apps.games.domain.fun import Reaction
from apps.games.domain.nicknames import clean_nickname, nickname_key, nickname_problem
from apps.games.domain.states import State
from apps.games.models import Answer, AnswerValue, Game, Participation, Player, Team
from apps.games.selectors import active_players
from apps.games.services.hosting import NETWORK_GRACE, create_game, end_test_games, lock_game
from apps.games.tokens import generate_player_token, hash_player_token
from apps.questions.domain.drafts import MAX_ANSWER, Kind, clean_text
from apps.questions.domain.word_order import arrange
from apps.questions.services.questions import report_error
from apps.quizzes.models import Quiz

# Above the 200 players promised, so that a few reconnections under a new name still fit.
MAX_PLAYERS = 250
# A game ends after an hour without activity, so its last activity may be a minute old.
ACTIVITY_PRECISION = timedelta(minutes=1)
TEST_NICKNAME = "Élève test"
_random = SystemRandom()


class AnswerRefused(Exception):  # noqa: N818 - a refusal, not a failure
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def join_game(game: Game, nickname: str) -> str:
    """Add a player and return the secret token of their cookie."""
    nickname = clean_nickname(nickname)
    if problem := nickname_problem(nickname, list_blocked_words()):
        raise BusinessError(problem)
    # Players enter one at a time, so only what needs the lock comes after it.
    with transaction.atomic():
        return _enter(lock_game(game.pk), nickname)


def start_test_game(quiz: Quiz, *, teacher: User) -> tuple[Game, str]:
    """Create a game for the teacher alone. Return it with the token of their player."""
    end_test_games(teacher)
    with transaction.atomic():
        game = create_game(quiz, teacher=teacher, is_test=True)
        return game, join_game(game, TEST_NICKNAME)


def send_reaction(player: Player, reaction: Reaction) -> None:
    """Show an emoji on the big screen. It is not stored."""
    if active_players(player.game_id).filter(pk=player.pk, game__state=State.LOBBY).exists():
        broadcast.reaction_sent(player.game_id, reaction)


@transaction.atomic
def submit_answer(
    player: Player, *, position: int, value: AnswerValue, received_at: datetime
) -> None:
    """Save the answer. Sending the same one again is accepted and changes nothing."""
    is_open = _share_lock_if_open(player.game_id, position)
    participation = (
        Participation.objects.select_related("question", "answer")
        .filter(player=player, player__removed_at=None, question__position=position)
        .first()
    )
    if participation is None:
        raise AnswerRefused("not_eligible")
    question = participation.question
    value = _clean_value(value, question.type, question.choices)

    if saved := getattr(participation, "answer", None):
        _require_same(saved, value)
        return
    assert question.opened_at and question.deadline  # noqa: S101 - participations need an opening
    if not is_open or received_at > question.deadline + NETWORK_GRACE:
        raise AnswerRefused("answer_too_late")
    if received_at < question.opened_at:
        raise AnswerRefused("answer_too_early")
    elapsed = (received_at - question.opened_at).total_seconds()
    try:
        with transaction.atomic():
            Answer.objects.create(
                participation=participation,
                value=value,
                received_at=received_at,
                elapsed_ms=round(elapsed * 1000),
            )
    except IntegrityError:
        # The same player answered at the same instant from another tab.
        _require_same(Answer.objects.get(participation=participation), value)
        return
    broadcast.host_info_changed(player.game_id)


def save_feedback(player: Player, *, position: int, understood: bool) -> None:
    saved = Participation.objects.filter(
        player=player,
        question__position=position,
        question__game__current_position=position,
        quality__isnull=False,
    ).update(understood=understood)
    if saved:
        broadcast.host_info_changed(player.game_id)


def report_game_question(player: Player, *, position: int, comment: str) -> None:
    """Report the question in the bank, once its answer has been shown."""
    question = (
        player.game.questions.select_related("original")
        .filter(position=position, closed_at__isnull=False)
        .first()
    )
    if question is None or question.original is None:
        raise BusinessError("Cette question ne peut pas être signalée.")
    report_error(question.original, comment)


def _enter(game: Game, nickname: str) -> str:
    if game.state == State.FINISHED:
        raise BusinessError("Cette partie est terminée.")
    if game.entry_locked:
        raise BusinessError("L'entrée est fermée. Demande à ton enseignant de l'ouvrir.")
    others = game.players.aggregate(
        same_name=Count("pk", filter=Q(nickname_key=nickname_key(nickname))),
        active=Count("pk", filter=Q(removed_at=None)),
    )
    if others["same_name"]:
        raise BusinessError(
            "Ce nom est déjà pris. Ajoute une lettre ou un chiffre, pas ton nom de famille."
        )
    if others["active"] >= MAX_PLAYERS:
        raise BusinessError("Cette partie est complète.")

    token = generate_player_token()
    Player.objects.create(
        game=game,
        team=_smallest_team(game) if game.team_count else None,
        nickname=nickname,
        nickname_key=nickname_key(nickname),
        token_hash=hash_player_token(token),
    )
    now = timezone.now()
    if now - game.last_activity_at > ACTIVITY_PRECISION:
        game.last_activity_at = now
        game.save(update_fields=["last_activity_at"])
    broadcast.host_info_changed(game.pk)
    return token


def _smallest_team(game: Game) -> Team | None:
    size = Count("players", filter=Q(players__removed_at=None))
    return game.teams.annotate(size=size).order_by("size", "position").first()


def _share_lock_if_open(game_id: int, position: int) -> bool:
    """Stop the question from closing during this transaction, without blocking other answers."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT state, current_position FROM games_game WHERE id = %s FOR SHARE", [game_id]
        )
        state, current_position = cursor.fetchone()
    return bool(state == State.QUESTION_OPEN and current_position == position)


def _clean_value(value: AnswerValue, question_type: str, choices: list[str]) -> AnswerValue:
    if Kind(question_type).has_choices:
        if isinstance(value, int) and 1 <= value <= len(choices):
            return value
    elif question_type == Kind.ORDRE:
        if isinstance(value, list) and arrange(choices, value):
            return value
    elif isinstance(value, str) and len(value) <= MAX_ANSWER and (text := clean_text(value)):
        return text
    raise AnswerRefused("invalid_message")


def _require_same(saved: Answer, value: AnswerValue) -> None:
    if saved.value != value:
        raise AnswerRefused("already_answered")
