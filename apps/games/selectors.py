from datetime import datetime
from typing import Any

from django.db.models import Count, F, Q, QuerySet, Sum
from django.templatetags.static import static
from django.utils import timezone

from apps.accounts.models import User
from apps.games.domain.fun import streak
from apps.games.domain.scoring import compute_ranks
from apps.games.domain.states import State
from apps.games.models import Answer, Game, GameQuestion, Participation, Player, Team
from apps.games.tokens import hash_player_token
from apps.questions.domain.drafts import Kind
from apps.questions.domain.themes import theme_of
from apps.questions.models import MediaFile

LEADERBOARD_SIZE = 5
PODIUM_SIZE = 3


def games_of(user: User) -> QuerySet[Game]:
    return Game.objects.all() if user.is_admin else Game.objects.filter(teacher=user)


def real_games_of(user: User) -> QuerySet[Game]:
    """Without the games that a teacher played alone to try a quiz."""
    return games_of(user).filter(is_test=False)


def find_open_game(pin: str) -> Game | None:
    """Students cannot enter a test game, even with its PIN."""
    return Game.objects.exclude(state=State.FINISHED).filter(pin=pin, is_test=False).first()


def find_player(token: str | None) -> Player | None:
    """Return the player that the cookie belongs to, unless the teacher removed them."""
    if not token:
        return None
    players = Player.objects.select_related("game").filter(removed_at=None)
    return players.filter(token_hash=hash_player_token(token)).first()


def active_players(game_id: int) -> QuerySet[Player]:
    return Player.objects.filter(game_id=game_id, removed_at=None)


def to_milliseconds(moment: datetime) -> int:
    return round(moment.timestamp() * 1000)


def public_state(game_id: int) -> dict[str, Any]:
    """What everyone in the game may see. Never contains an answer before the closing."""
    game = Game.objects.get(pk=game_id)
    state = State(game.state)
    data: dict[str, Any] = {
        "state": state.value,
        "version": game.state_version,
        "server_time": to_milliseconds(timezone.now()),
        "title": game.title,
        "position": game.current_position,
        "question_count": game.questions.count(),
    }
    if state in (State.QUESTION_OPEN, State.QUESTION_CLOSED):
        question = game.questions.select_related("image", "audio").get(
            position=game.current_position
        )
        if question.opened_at and question.opened_at > timezone.now():
            # Only the colours: the question itself leaves when the countdown is over.
            data["countdown"] = {
                "opens_at": to_milliseconds(question.opened_at),
                "theme": theme_of(question.topic_name),
            }
            data["question"] = None
        else:
            data["question"] = _describe_question(question)
        if state is State.QUESTION_CLOSED:
            data["solution"] = _describe_solution(question)
    elif state is State.LEADERBOARD:
        data["leaderboard"] = _best_players(game, LEADERBOARD_SIZE)
    elif state is State.FINISHED:
        data["leaderboard"] = _best_players(game, PODIUM_SIZE)
    if game.team_count and state in (State.LEADERBOARD, State.FINISHED):
        data["teams"] = ranked_teams(game_id)
    return data


def personal_state(player_id: int, state: str, position: int) -> dict[str, Any]:
    """What only this player may see."""
    player = Player.objects.select_related("team").get(pk=player_id)
    data: dict[str, Any] = {
        "nickname": player.nickname,
        "avatar": player.avatar,
        "score": player.score,
    }
    if player.team:
        data["team"] = str(player.team)
    if state != State.LOBBY and state != State.QUESTION_OPEN:
        better = active_players(player.game_id).filter(score__gt=player.score)
        data["rank"] = better.count() + 1
        data["player_count"] = active_players(player.game_id).count()
        if player.team:
            better_teams = Team.objects.filter(game=player.game_id, score__gt=player.team.score)
            data["team_rank"] = better_teams.count() + 1
    if state in (State.QUESTION_OPEN, State.QUESTION_CLOSED):
        data |= _personal_question(player, state, position)
    return data


def host_info(game_id: int) -> dict[str, Any]:
    """What only the teacher sees next to the public state."""
    game = Game.objects.get(pk=game_id)
    players = active_players(game_id)
    data: dict[str, Any] = {
        "entry_locked": game.entry_locked,
        "player_count": players.count(),
    }
    if game.state == State.LOBBY:
        rows = players.values("id", "nickname", "avatar", team_position=F("team__position"))
        data["players"] = [row | {"avatar": avatar_address(row["avatar"])} for row in rows]
    else:
        participations = Participation.objects.filter(
            question__game=game,
            question__position=game.current_position,
            player__removed_at=None,
        )
        data |= participations.aggregate(
            answered_count=Count("answer"),
            expected_count=Count("pk", filter=Q(was_present=True) | Q(answer__isnull=False)),
            understood_count=Count("pk", filter=Q(understood=True)),
            to_review_count=Count("pk", filter=Q(understood=False)),
        )
    return data


def avatar_address(avatar: str) -> str:
    return static(f"img/avatars/{avatar}.svg")


def _describe_question(question: GameQuestion) -> dict[str, Any]:
    assert question.opened_at and question.deadline  # noqa: S101 - true for an opened question
    choices: list[Any] = question.choices
    if question.type == Kind.QCM_IMAGE:
        # The name of a picture is the answer in full letters, so it stays here.
        pictures = question.choice_pictures.select_related("image")
        choices = [_describe_image(picture.image) for picture in pictures]
    return {
        "position": question.position,
        "type": question.type,
        "theme": theme_of(question.topic_name),
        "statement": question.statement,
        "choices": choices,
        "time_limit": question.time_limit,
        "opened_at": to_milliseconds(question.opened_at),
        "deadline": to_milliseconds(question.deadline),
        "image": _describe_image(question.image),
        "audio": question.audio.file.url if question.audio else None,
    }


def _describe_image(image: MediaFile | None) -> dict[str, str] | None:
    return {"address": image.file.url, "text": image.alternative_text} if image else None


def _describe_solution(question: GameQuestion) -> dict[str, Any]:
    participations = question.participations.filter(player__removed_at=None)
    if Kind(question.type).has_choices:
        text = question.choices[(question.correct_choice or 1) - 1]
        answers = Answer.objects.filter(participation__in=participations)
        counts = dict(answers.values_list("value").annotate(count=Count("pk")))
        distribution = [counts.get(n, 0) for n in range(1, len(question.choices) + 1)]
    else:
        is_order = question.type == Kind.ORDRE
        text = (" " if is_order else " ou ").join(question.accepted_answers)
        answered = participations.filter(answer__isnull=False)
        qualities = ("1", "0") if is_order else ("1", "0.5", "0")
        distribution = [answered.filter(quality=quality).count() for quality in qualities]
    return {
        "correct_choice": question.correct_choice,
        "text": text,
        "explanation": question.explanation,
        "distribution": distribution,
        "can_report": question.original_id is not None,
    }


def _personal_question(player: Player, state: str, position: int) -> dict[str, Any]:
    participation = (
        Participation.objects.select_related("answer")
        .filter(player=player, question__position=position)
        .first()
    )
    if participation is None:
        return {"is_playing": False}
    answer = getattr(participation, "answer", None)
    data: dict[str, Any] = {"is_playing": True, "answer": answer.value if answer else None}
    if state == State.QUESTION_CLOSED:
        data["result"] = {
            "quality": float(participation.quality or 0),
            "points": participation.points or 0,
            "understood": participation.understood,
            "streak": _streak(player),
        }
    return data


def _streak(player: Player) -> int:
    graded = Participation.objects.filter(player=player, quality__isnull=False)
    qualities = graded.order_by("-question__position").values_list("quality", flat=True)
    return streak(float(quality or 0) for quality in qualities)


def ranked_teams(game_id: int) -> list[dict[str, Any]]:
    size = Count("players", filter=Q(players__removed_at=None))
    teams = Team.objects.filter(game=game_id).annotate(size=size).order_by("-score", "position")
    ranks = compute_ranks({team.pk: team.score for team in teams})
    return [
        {"rank": ranks[team.pk], "name": str(team), "score": team.score, "player_count": team.size}
        for team in teams
    ]


def _best_players(game: Game, size: int) -> list[dict[str, Any]]:
    """The best players, with their place before the last question to show who moved."""
    last = Q(participations__question__position=game.current_position)
    players = list(
        active_players(game.pk)
        .annotate(gained=Sum("participations__points", filter=last, default=0))
        .order_by("joined_at", "pk")
    )
    ranks = compute_ranks({player.pk: player.score for player in players})
    before = {player.pk: player.score - player.gained for player in players}
    earlier_ranks = compute_ranks(before)
    # Players keep their join order inside a rank, because sorting is stable.
    players.sort(key=lambda player: ranks[player.pk])
    return [
        {
            "rank": ranks[player.pk],
            "nickname": player.nickname,
            "avatar": avatar_address(player.avatar),
            "score": player.score,
            "previous_rank": earlier_ranks[player.pk],
            "previous_score": before[player.pk],
        }
        for player in players[:size]
    ]


def with_player_count(games: QuerySet[Game]) -> QuerySet[Game]:
    # Django ignores the default order of a model as soon as rows are grouped.
    active = Count("players", filter=Q(players__removed_at=None))
    return (
        games.select_related("teacher", "classroom")
        .annotate(player_count=active)
        .order_by("-created_at")
    )
