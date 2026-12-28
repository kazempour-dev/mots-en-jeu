from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

from django.db.models import Avg, Count, Min, Q, QuerySet

from apps.accounts.models import User
from apps.games.domain.scoring import compute_ranks
from apps.games.domain.states import State
from apps.games.models import Game, Participation, Player
from apps.games.selectors import active_players, describe_answer, real_games_of
from apps.questions.domain.drafts import Kind
from apps.reports.domain.rates import (
    REVIEW_BELOW,
    Change,
    QuestionRate,
    Rate,
    compare,
    hardest,
    to_percent,
    to_teach_again,
)

COMMON_MISTAKES = 3


@dataclass(frozen=True)
class Report:
    """Success rates over one or several games."""

    total: Rate | None
    questions: list[QuestionRate]
    hardest: list[QuestionRate]
    topics: list[Rate]
    levels: list[Rate]
    teach_again: list[Rate]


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
    topics = sorted(_group_rates(counted, "question__topic_name"), key=lambda r: r.percent)
    totals = counted.aggregate(**_MEASURES)
    return Report(
        total=_rate("Toutes les questions", totals) if totals["expected"] else None,
        questions=questions,
        hardest=hardest(questions),
        topics=topics,
        teach_again=to_teach_again(topics),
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


@dataclass(frozen=True)
class Comparison:
    before: Game
    after: Game
    total: Change
    topics: list[Change]


def compare_games(before: Game, after: Game) -> Comparison | None:
    """What the class did better, or less well, in the later of two games."""
    first, second = (build_report(Game.objects.filter(pk=game.pk)) for game in (before, after))
    if first.total is None or second.total is None:
        return None
    return Comparison(
        before,
        after,
        total=Change(first.total.label, first.total, second.total),
        topics=compare(first.topics, second.topics),
    )


def questions_to_review(report: Report) -> list[int]:
    """The questions of the bank that the class missed most, the hardest first."""
    missed = [rate for rate in report.questions if rate.percent < REVIEW_BELOW]
    missed.sort(key=lambda rate: rate.percent)
    return list(dict.fromkeys(rate.original_id for rate in missed if rate.original_id))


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
    wrong = _wrong_answers(counted)
    return [
        QuestionRate(
            **_common(_name(row), row),
            type=row["question__type"],
            level=row["question__level"],
            topic=row["question__topic_name"],
            understood=row["understood_count"],
            to_review=row["to_review_count"],
            original_id=row["question__original"],
            wrong_answers=wrong.get(_name(row), ()),
        )
        for row in rows
    ]


def _wrong_answers(
    counted: QuerySet[Participation],
) -> dict[str, tuple[tuple[str, int], ...]]:
    """The mistakes that several players made, for each question."""
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    rows = counted.filter(quality=0, answer__isnull=False).values(
        "question__statement",
        "question__type",
        "question__accepted_answers",
        "question__choices",
        "answer__value",
    )
    for row in rows:
        text = describe_answer(row["answer__value"], row["question__choices"])
        if row["question__type"] == Kind.TEXTE:
            text = text.strip().lower()
        # Typed answers are erased together with the names.
        if text:
            counts[_name(dict(row))][text] += 1
    return {
        name: tuple((text, n) for text, n in found.most_common(COMMON_MISTAKES) if n > 1)
        for name, found in counts.items()
    }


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
