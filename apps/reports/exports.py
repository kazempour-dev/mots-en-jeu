"""CSV files made from the reports."""

from collections.abc import Iterable, Mapping

from apps.core.csv_files import write_rows
from apps.reports.domain.rates import QuestionRate, neutralise
from apps.reports.selectors import PlayerResult

QUESTION_COLUMNS = (
    "enonce",
    "type",
    "niveau",
    "theme",
    "participants",
    "reponses",
    "reussite_pourcent",
    "compris",
    "a_revoir",
    "erreurs_frequentes",
)
PLAYER_COLUMNS = ("rang", "pseudo", "points", "questions", "reponses", "reussite_pourcent")


def export_questions(rates: Iterable[QuestionRate]) -> str:
    return _write(
        QUESTION_COLUMNS,
        (
            {
                "enonce": rate.label,
                "type": rate.type,
                "niveau": rate.level,
                "theme": rate.topic,
                "participants": rate.expected,
                "reponses": rate.answered,
                "reussite_pourcent": rate.percent,
                "compris": rate.understood,
                "a_revoir": rate.to_review,
                "erreurs_frequentes": " | ".join(f"{text} ({n})" for text, n in rate.wrong_answers),
            }
            for rate in rates
        ),
    )


def export_players(results: Iterable[PlayerResult]) -> str:
    return _write(
        PLAYER_COLUMNS,
        (
            {
                "rang": result.rank,
                "pseudo": result.label,
                "points": result.score,
                "questions": result.expected,
                "reponses": result.answered,
                "reussite_pourcent": result.percent,
            }
            for result in results
        ),
    )


def _write(columns: Iterable[str], rows: Iterable[Mapping[str, str | int]]) -> str:
    safe = ({name: neutralise(str(value)) for name, value in row.items()} for row in rows)
    return write_rows(columns, safe)
