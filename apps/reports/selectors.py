from dataclasses import dataclass
from typing import Any

from django.db.models import Avg, Count, Min, Q, QuerySet

from apps.accounts.models import User
from apps.games.domain.scoring import compute_ranks
from apps.games.domain.states import State
from apps.games.models import Game, Participation, Player
from apps.games.selectors import active_players, real_games_of
from apps.questions.domain.drafts import Kind
from apps.reports.domain.rates import QuestionRate, Rate, hardest, to_percent


@dataclass(frozen=True)
class Report:
    """Success rates over one or several games."""

    total: Rate | None
    questions: list[QuestionRate]
    hardest: list[QuestionRate]
    topics: list[Rate]
    levels: list[Rate]


@dataclass(frozen=True)
class GameRate(Rate):
    game: Game


@dataclass(frozen=True)
class PlayerResult(Rate):
    rank: int
    score: int


def finished_games(user: User) -> QuerySet[Game]:
    games = real_games_of(user).filter(state=State.FINISHED)
    return games.select_related("teacher", "classroom")


def build_report(games: QuerySet[Game]) -> Report:
    counted = _counted(games)
    questions = _question_rates(counted)
    totals = counted.aggregate(**_MEASURES)
    return Report(
        total=_rate("Toutes les questions", totals) if totals["expected"] else None,
        questions=questions,
        hardest=hardest(questions),
        topics=sorted(_group_rates(counted, "question__topic_name"), key=lambda r: r.percent),
        levels=sorted(_group_rates(counted, "question__level"), key=lambda r: r.label),
    )


def game_rates(games: QuerySet[Game]) -> list[GameRate]:
    """The rate of each game, latest first. Games without any answer expected are left out."""
    measures = {row["question__game"]: row for row in _measure(_counted(games), "question__game")}
    return [
        GameRate(**_common(game.title, measures[game.pk]), game=game)
        for game in games.order_by("-finished_at")
        if game.pk in measures
    ]


def player_results(game: Game) -> list[PlayerResult]:
    players = list(active_players(game.pk))
    ranks = compute_ranks({player.pk: player.score for player in players})
    counted = _counted(Game.objects.filter(pk=game.pk))
    measures = {row["player"]: row for row in _measure(counted, "player")}
    results = [_player_result(player, ranks[player.pk], measures) for player in players]
    return sorted(results, key=lambda result: result.rank)


_MEASURES: dict[str, Any] = {
    "average": Avg("quality"),
    "expected": Count("pk"),
    "answered": Count("answer"),
}


def _counted(games: QuerySet[Game]) -> QuerySet[Participation]:
    """Graded questions of the players who were there or who answered. See decision D24."""
    was_there = Q(was_present=True) | Q(answer__isnull=False)
    return Participation.objects.filter(
        was_there, question__game__in=games, quality__isnull=False, player__removed_at=None
    )


def _measure(counted: QuerySet[Participation], *fields: str, **extra: Any) -> list[dict[str, Any]]:
    return list(counted.values(*fields).annotate(**_MEASURES, **extra))


def _question_rates(counted: QuerySet[Participation]) -> list[QuestionRate]:
    # A corrected question has another statement: its results are not mixed with the old ones.
    rows = _measure(
        counted,
        "question__original",
        "question__statement",
        "question__accepted_answers",
        "question__type",
        "question__level",
        "question__topic_name",
        understood_count=Count("pk", filter=Q(understood=True)),
        to_review_count=Count("pk", filter=Q(understood=False)),
        first_position=Min("question__position"),
    )
    rows.sort(key=lambda row: (row["first_position"], _name(row)))
    return [
        QuestionRate(
            **_common(_name(row), row),
            type=row["question__type"],
            level=row["question__level"],
            topic=row["question__topic_name"],
            understood=row["understood_count"],
            to_review=row["to_review_count"],
        )
        for row in rows
    ]


def _name(row: dict[str, Any]) -> str:
    """Questions with words to order often share one statement: only the sentence differs."""
    statement: str = row["question__statement"]
    if row["question__type"] != Kind.ORDRE:
        return statement
    return f"{statement.rstrip('.')}\u00a0: {' '.join(row['question__accepted_answers'])}"


def _group_rates(counted: QuerySet[Participation], field: str) -> list[Rate]:
    return [_rate(row[field], row) for row in _measure(counted, field)]


def _player_result(player: Player, rank: int, measures: dict[int, dict[str, Any]]) -> PlayerResult:
    # Somebody who joined after the last question has nothing to measure.
    nothing = {"average": 0, "expected": 0, "answered": 0}
    row = measures.get(player.pk, nothing)
    return PlayerResult(**_common(player.nickname, row), rank=rank, score=player.score)


def _rate(label: str, row: dict[str, Any]) -> Rate:
    return Rate(**_common(label, row))


def _common(label: str, row: dict[str, Any]) -> dict[str, Any]:
    return {
        "label": label,
        "percent": to_percent(row["average"]) if row["expected"] else 0,
        "expected": row["expected"],
        "answered": row["answered"],
    }
