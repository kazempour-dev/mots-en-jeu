from bisect import bisect_right
from datetime import datetime
from fractions import Fraction
from typing import Any

from django.db.models import Avg, Count, F, Max, Q, QuerySet, Sum
from django.utils import timezone

from apps.accounts.models import User
from apps.core import praise
from apps.games.domain import feedback
from apps.games.domain.awards import MIN_STREAK, Award, Record, give_awards, to_percent
from apps.games.domain.fun import colour_of, streak
from apps.games.domain.scoring import compute_ranks
from apps.games.domain.states import State
from apps.games.models import Answer, AnswerValue, Game, GameQuestion, Participation, Player, Team
from apps.games.tokens import hash_player_token
from apps.questions.domain.drafts import Kind
from apps.questions.domain.word_order import arrange
from apps.questions.models import MediaFile
from apps.questions.selectors import practice_questions

LEADERBOARD_SIZE = 5
PODIUM_SIZE = 3


def games_of(user: User) -> QuerySet[Game]:
    """Administrators do not host the games of visitors: they only watch and stop them."""
    if user.is_admin:
        return Game.objects.exclude(teacher=None)
    return Game.objects.filter(teacher=user)


def find_guest_game(public_id: object) -> Game | None:
    """The game of a visitor. The caller has read its number in their session."""
    if not isinstance(public_id, str):
        return None
    return Game.objects.filter(teacher=None, public_id=public_id).first()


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
        "mode": game.mode,
    }
    if state is State.QUESTION_CLOSED and not game.is_competitive:
        # An assessment gives no answer before the end: the next question may be close to it.
        return data
    if state in (State.QUESTION_OPEN, State.QUESTION_CLOSED):
        question = game.questions.select_related("image", "audio").get(
            position=game.current_position
        )
        if question.opened_at and question.opened_at > timezone.now():
            # The question itself leaves when the countdown is over.
            data["countdown"] = {"opens_at": to_milliseconds(question.opened_at)}
            data["question"] = None
        else:
            data["question"] = _describe_question(question)
        if state is State.QUESTION_CLOSED:
            data["solution"] = _describe_solution(question)
    elif state in (State.LEADERBOARD, State.FINISHED) and game.is_competitive:
        is_over = state is State.FINISHED
        data["leaderboard"] = _best_players(game, PODIUM_SIZE if is_over else LEADERBOARD_SIZE)
        data["goal"] = class_goal(game_id)
        if is_over:
            data["awards"] = _describe_awards(game)
    if state is State.FINISHED and game.finished_at:
        # The phones wait for the podium of the big screen, counted from this moment.
        data["ended_at"] = to_milliseconds(game.finished_at)
    if game.team_count and state in (State.LEADERBOARD, State.FINISHED):
        data["teams"] = ranked_teams(game_id)
    return data


def personal_state(player_id: int, state: str, position: int) -> dict[str, Any]:
    """What only this player may see."""
    game_id = Player.objects.values_list("game", flat=True).get(pk=player_id)
    return personal_states(game_id, state, position, only=player_id)[player_id]


def personal_states(
    game_id: int, state: str, position: int, *, only: int | None = None
) -> dict[int, dict[str, Any]]:
    """What each player alone may see, by player.

    Computed together: one by one, 200 players needed more than 1000 queries after each question.
    """
    game = Game.objects.get(pk=game_id)
    # A player who has just been removed may still ask for their own state.
    wanted = Player.objects.filter(pk=only) if only else active_players(game_id)
    players = list(wanted.select_related("team"))
    found: dict[int, dict[str, Any]] = {}
    for player in players:
        found[player.pk] = {"nickname": player.nickname}
        if game.is_competitive:
            found[player.pk]["score"] = player.score
        if player.team:
            found[player.pk]["team"] = str(player.team)
    parts: list[dict[int, dict[str, Any]]] = []
    if game.is_competitive and state not in (State.LOBBY, State.QUESTION_OPEN):
        parts.append(_personal_places(game, players))
    if state in (State.QUESTION_OPEN, State.QUESTION_CLOSED):
        parts.append(_personal_questions(game, players, state, position))
    elif state == State.FINISHED:
        parts.append(_personal_reviews(game, players))
    for part in parts:
        for player_id, data in part.items():
            found[player_id] |= data
    return found


def class_goal(game_id: int) -> dict[str, Any]:
    """How far the whole class is from the goal it shares."""
    average = _expected_answers(game_id).aggregate(average=Avg("quality"))["average"]
    percent = to_percent(Fraction(average or 0))
    return {
        "percent": percent,
        "target": feedback.CLASS_GOAL,
        "is_reached": percent >= feedback.CLASS_GOAL,
    }


def awards_of(game: Game) -> list[Award[Player]]:
    players = {player.pk: player for player in active_players(game.pk).order_by("joined_at", "pk")}
    qualities: dict[int, dict[int, Fraction]] = {pk: {} for pk in players}
    rows = _expected_answers(game.pk).values_list("player", "question__position", "quality")
    for player_id, position, quality in rows:
        qualities[player_id][position] = Fraction(quality or 0)
    records = {
        pk: Record(qualities[pk], team=player.team_id if game.team_count else None)
        for pk, player in players.items()
    }
    # A game ended early is judged on what was played.
    played = len({position for found in qualities.values() for position in found})
    awards = give_awards(records, question_count=played)
    return [Award(item.title, item.reason, [players[pk] for pk in item.winners]) for item in awards]


def _expected_answers(game_id: int) -> QuerySet[Participation]:
    """Graded questions of the players who were there or who answered. See decision D24."""
    return Participation.objects.filter(
        Q(was_present=True) | Q(answer__isnull=False),
        question__game=game_id,
        quality__isnull=False,
        player__removed_at=None,
    )


def _describe_awards(game: Game) -> list[dict[str, Any]]:
    return [
        {
            "title": award.title,
            "reason": award.reason,
            "winners": [
                {"nickname": player.nickname, "colour": colour_of(player.pk)}
                for player in award.winners
            ],
        }
        for award in awards_of(game)
    ]


def _personal_places(game: Game, players: list[Player]) -> dict[int, dict[str, Any]]:
    """Everybody reads their own rank during the game, and how it moved with the last question.

    At the end, the lower half reads its progress and the next place instead.
    """
    score_of = dict(active_players(game.pk).values_list("pk", "score"))
    scores = sorted(score_of.values())
    teams = Team.objects.filter(game=game).values_list("score", flat=True)
    team_scores = sorted(teams) if game.team_count else []
    done = _expected_answers(game.pk).filter(player__in=players).order_by()
    counts = {
        player_id: (right, played)
        for player_id, right, played in done.values_list("player").annotate(
            right=Count("pk", filter=Q(quality=1)), played=Count("pk")
        )
    }
    gained = _points_of_last_question(game) if game.state == State.LEADERBOARD else {}
    earlier = sorted(score - gained.get(pk, 0) for pk, score in score_of.items())
    places = {}
    for player in players:
        right_count, played_count = counts.get(player.pk, (0, 0))
        data = {
            "player_count": len(scores),
            "right_count": right_count,
            "played_count": played_count,
        }
        not_better = bisect_right(scores, player.score)
        rank = len(scores) - not_better + 1
        is_over = game.state == State.FINISHED
        if not is_over or feedback.may_see_rank(rank, len(scores)):
            data["rank"] = rank
        if rank > 1 and not (is_over and "rank" in data):
            data["points_to_next"] = scores[not_better] - player.score
        if game.state == State.LEADERBOARD:
            before = player.score - gained.get(player.pk, 0)
            data["previous_score"] = before
            # Before the first question nobody had a place.
            if game.current_position > 1:
                data["previous_rank"] = len(earlier) - bisect_right(earlier, before) + 1
        if player.team:
            better_teams = len(team_scores) - bisect_right(team_scores, player.team.score)
            data["team_rank"] = better_teams + 1
        places[player.pk] = data
    return places


def _podium_places(game: Game, players: list[Player]) -> dict[int, int]:
    """The place that the big screen shows: the first three players, or the first team.

    The third of three players reads it too, because everybody sees it on the podium.
    """
    if not game.is_competitive:
        return {}
    if game.team_count:
        best = Team.objects.filter(game=game).aggregate(best=Max("score"))["best"]
        return {one.pk: 1 for one in players if one.score and one.team and one.team.score == best}
    scores = sorted(active_players(game.pk).values_list("score", flat=True))
    ranks = {one.pk: len(scores) - bisect_right(scores, one.score) + 1 for one in players}
    return {pk: rank for pk, rank in ranks.items() if rank <= PODIUM_SIZE}


def _personal_reviews(game: Game, players: list[Player]) -> dict[int, dict[str, Any]]:
    rows_of: dict[int, list[Participation]] = {player.pk: [] for player in players}
    rows = (
        _expected_answers(game.pk)
        .filter(player__in=players)
        .select_related("question__original", "answer")
        .order_by("question__position")
    )
    for row in rows:
        rows_of[row.player_id].append(row)
    played_of = {
        player_id: [_to_played(row) for row in rows_of[player_id]] for player_id in rows_of
    }
    weak_of = {player_id: feedback.topics_to_review(played_of[player_id]) for player_id in rows_of}
    topics = {item.topic_id for weak in weak_of.values() for item in weak}
    can_practise = set(
        practice_questions().filter(topic__in=topics).order_by().values_list("level", "topic")
    )
    levels = set(practice_questions().order_by().values_list("level", flat=True).distinct())
    places = _podium_places(game, players)
    return {
        player.pk: {
            **_review(
                game, rows_of[player.pk], played_of[player.pk], weak_of[player.pk], can_practise
            ),
            "celebration": _celebration(
                player, played_of[player.pk], weak_of[player.pk], levels, places.get(player.pk)
            ),
        }
        for player in players
    }


def _celebration(
    player: Player,
    played: list[feedback.Played],
    weak: list[feedback.Played],
    levels: set[str],
    place: int | None,
) -> dict[str, Any]:
    right = sum(item.quality == 1 for item in played)
    answered = sum(item.has_answer for item in played)
    group = praise.choose_group(right=right, played=len(played), place=place, score=player.score)
    tone = praise.choose_tone(group, right=right, played=len(played), answered=answered)
    hardest = max((item.level for item in played), default="")
    return {
        "group": group.value,
        "title": praise.choose_title(tone, group),
        "sentence": praise.choose_sentence(tone, player.pk),
        "next": praise.next_step(
            group,
            right=right,
            played=len(played),
            topic=weak[0].topic if weak else "",
            harder_level=praise.harder_level(hardest, levels),
        ),
        **({"place": place} if group == praise.Group.WINNER else {}),
    }


def _to_played(row: Participation) -> feedback.Played:
    return feedback.Played(
        level=row.question.level,
        topic=row.question.topic_name,
        topic_id=row.question.original.topic_id if row.question.original else None,
        quality=Fraction(row.quality or 0),
        has_answer=hasattr(row, "answer"),
    )


def _review(
    game: Game,
    rows: list[Participation],
    played: list[feedback.Played],
    weak: list[feedback.Played],
    can_practise: set[tuple[str, int]],
) -> dict[str, Any]:
    review: dict[str, Any] = {
        "fact": feedback.positive_fact(played),
        "right_count": sum(item.quality == 1 for item in played),
        "played_count": len(played),
        "topics": [
            {
                "level": item.level,
                "name": item.topic,
                "id": item.topic_id if (item.level, item.topic_id) in can_practise else None,
            }
            for item in weak
        ],
    }
    if not game.is_competitive:
        # The answers were held back until now.
        review["questions"] = [
            {
                "statement": row.question.statement,
                "quality": float(row.quality or 0),
                "answer": _answer_text(row),
                "solution": _solution_text(row.question),
                "explanation": row.question.explanation,
            }
            for row in rows
        ]
    return {"review": review}


def _answer_text(row: Participation) -> str:
    answer = getattr(row, "answer", None)
    return describe_answer(answer.value, row.question.choices) if answer else ""


def describe_answer(value: AnswerValue, choices: list[str]) -> str:
    if isinstance(value, int):
        return choices[value - 1]
    if isinstance(value, list):
        return " ".join(arrange(choices, value) or [])
    return value


def _solution_text(question: GameQuestion) -> str:
    if Kind(question.type).has_choices:
        return str(question.choices[(question.correct_choice or 1) - 1])
    separator = " " if question.type == Kind.ORDRE else " ou "
    return separator.join(question.accepted_answers)


def host_info(game_id: int) -> dict[str, Any]:
    """What only the teacher sees next to the public state."""
    game = Game.objects.get(pk=game_id)
    players = active_players(game_id)
    data: dict[str, Any] = {
        "entry_locked": game.entry_locked,
        "player_count": players.count(),
        "is_paused": game.is_paused,
        "next_at": to_milliseconds(game.next_at) if game.next_at else None,
    }
    if game.state == State.LOBBY:
        rows = players.values("id", "nickname", team_position=F("team__position"))
        data["players"] = [row | {"colour": colour_of(row["id"])} for row in rows]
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
        "level": question.level,
        "topic": question.topic_name,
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
        answers = Answer.objects.filter(participation__in=participations)
        counts = dict(answers.values_list("value").annotate(count=Count("pk")))
        distribution = [counts.get(n, 0) for n in range(1, len(question.choices) + 1)]
    else:
        is_order = question.type == Kind.ORDRE
        answered = participations.filter(answer__isnull=False)
        qualities = ("1", "0") if is_order else ("1", "0.5", "0")
        distribution = [answered.filter(quality=quality).count() for quality in qualities]
    return {
        "correct_choice": question.correct_choice,
        "text": _solution_text(question),
        "explanation": question.explanation,
        "distribution": distribution,
        "can_report": question.original_id is not None,
        "streak_count": _count_streaks(question),
    }


def _count_streaks(question: GameQuestion) -> int:
    """How many players have just given three right answers in a row."""
    first = question.position - MIN_STREAK + 1
    if first < 1:
        return 0
    right = Participation.objects.filter(
        question__game=question.game_id,
        question__position__range=(first, question.position),
        quality=1,
        player__removed_at=None,
    )
    counts = right.values("player").annotate(count=Count("pk")).filter(count=MIN_STREAK)
    return counts.count()


def _personal_questions(
    game: Game, players: list[Player], state: str, position: int
) -> dict[int, dict[str, Any]]:
    rows = Participation.objects.select_related("answer").filter(
        player__in=players, question__game=game, question__position=position
    )
    shows_result = state == State.QUESTION_CLOSED and game.is_competitive
    streaks = _streaks(players) if shows_result else {}
    found: dict[int, dict[str, Any]] = {player.pk: {"is_playing": False} for player in players}
    for row in rows:
        answer = getattr(row, "answer", None)
        data: dict[str, Any] = {"is_playing": True, "answer": answer.value if answer else None}
        if shows_result:
            data["result"] = {
                "quality": float(row.quality or 0),
                "points": row.points or 0,
                "understood": row.understood,
                "streak": streaks.get(row.player_id, 0),
            }
        found[row.player_id] = data
    return found


def _streaks(players: list[Player]) -> dict[int, int]:
    graded = Participation.objects.filter(player__in=players, quality__isnull=False)
    qualities: dict[int, list[float]] = {}
    rows = graded.order_by("-question__position").values_list("player", "quality")
    for player_id, quality in rows:
        qualities.setdefault(player_id, []).append(float(quality or 0))
    return {player_id: streak(found) for player_id, found in qualities.items()}


def ranked_teams(game_id: int) -> list[dict[str, Any]]:
    size = Count("players", filter=Q(players__removed_at=None))
    teams = Team.objects.filter(game=game_id).annotate(size=size).order_by("-score", "position")
    ranks = compute_ranks({team.pk: team.score for team in teams})
    return [
        {"rank": ranks[team.pk], "name": str(team), "score": team.score, "player_count": team.size}
        for team in teams
    ]


def _points_of_last_question(game: Game) -> dict[int, int]:
    rows = Participation.objects.filter(
        question__game=game, question__position=game.current_position
    )
    return {player_id: points or 0 for player_id, points in rows.values_list("player", "points")}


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
            "colour": colour_of(player.pk),
            "score": player.score,
            "previous_rank": earlier_ranks[player.pk],
            "previous_score": before[player.pk],
        }
        for player in players[: feedback.shown_rows(len(players), most=size)]
    ]


def with_player_count(games: QuerySet[Game]) -> QuerySet[Game]:
    # Django ignores the default order of a model as soon as rows are grouped.
    active = Count("players", filter=Q(players__removed_at=None))
    return (
        games.select_related("teacher", "classroom")
        .annotate(player_count=active)
        .order_by("-created_at")
    )
