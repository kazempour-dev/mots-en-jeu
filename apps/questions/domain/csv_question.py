"""Turn one CSV row into a question, without looking at the database."""

from collections.abc import Mapping
from dataclasses import dataclass

from apps.questions.domain.csv_example import EXAMPLE_SOURCE
from apps.questions.domain.drafts import (
    ANSWER_SEPARATOR,
    DEFAULT_TIME,
    MAX_CHOICES,
    Kind,
    Part,
    QuestionDraft,
    clean_sentence,
    clean_text,
    validate_draft,
)
from apps.questions.domain.problems import RowProblem

LEVELS = ("A1", "A2", "B1", "B2", "C1")

_COLUMN_OF_PART = {
    Part.STATEMENT: "enonce",
    Part.CHOICES: "choix",
    Part.CORRECT_CHOICE: "reponse",
    Part.ANSWERS: "reponse",
    Part.EXPLANATION: "explication",
    Part.TIME_LIMIT: "duree",
}
_FIX_WHEN_EMPTY = {
    "theme": "Écrivez le nom d'un thème du site, par exemple « Articles ».",
    "source": f"Pour vos propres questions, écrivez « {EXAMPLE_SOURCE} ».",
    "licence": "Pour vos propres questions, recopiez la licence de l'exemple du modèle.",
    "attribution": "Dites qui a écrit la question. Vous pouvez recopier l'exemple du modèle.",
}
_FIX_OF_PART = {
    Part.STATEMENT: "Écrivez une question courte dans cette colonne.",
    Part.CHOICES: "Remplissez choix_1 et choix_2, puis choix_3 et choix_4 si besoin, "
    "avec des textes différents.",
    Part.CORRECT_CHOICE: "Écrivez seulement 1, 2, 3 ou 4.",
    Part.ANSWERS: "Séparez les réponses par une barre, par exemple : petit|petite.",
    Part.EXPLANATION: "Raccourcissez l'explication.",
    Part.TIME_LIMIT: "Vous pouvez laisser la case vide : ce sera 20 secondes.",
}
_FIX_FOR_PICTURES = (
    "Écrivez les noms de quatre images différentes de la médiathèque, de choix_1 à choix_4."
)
_FIX_FOR_ORDER = "Séparez les mots par une barre, par exemple : Je|travaille|ici."


@dataclass(frozen=True)
class ParsedQuestion:
    draft: QuestionDraft
    external_id: str
    level: str
    topic: str
    image: str
    audio: str
    source: str
    source_url: str
    licence: str
    attribution: str
    modified: bool


def parse_question(raw: Mapping[str, str]) -> tuple[ParsedQuestion | None, list[RowProblem]]:
    """Return the question, or None with the reasons in French."""
    values = {name: clean_text(value) for name, value in raw.items()}
    errors: list[RowProblem] = []

    def get(name: str) -> str:
        return values.get(name, "")

    kind_name = get("type").lower()
    if kind_name not in tuple(Kind):
        problem = f"« {kind_name[:20]} » n'existe pas." if kind_name else "la case est vide."
        return None, [RowProblem("type", problem, "Écrivez qcm, qcm_image, texte ou ordre.")]
    kind = Kind(kind_name)

    level = get("niveau").upper()
    if level not in LEVELS:
        problem = f"« {level[:20]} » n'existe pas." if level else "la case est vide."
        errors.append(RowProblem("niveau", problem, "Écrivez A1, A2, B1, B2 ou C1."))
    errors += [
        RowProblem(name, "la case est vide.", fix)
        for name, fix in _FIX_WHEN_EMPTY.items()
        if not get(name)
    ]

    strict_accents = _parse_flag("accents_stricts", get("accents_stricts"), errors)
    modified = _parse_flag("modifiee", get("modifiee"), errors)
    time_limit = _parse_number("duree", get("duree"), DEFAULT_TIME, errors)

    choices = tuple(get(f"choix_{number}") for number in range(1, MAX_CHOICES + 1))
    if kind is Kind.QCM:
        choices = tuple(clean_sentence(choice) for choice in choices)
    if not kind.has_choices and any(choices):
        errors.append(
            RowProblem(
                "choix",
                f"une question « {kind} » n'a pas de choix.",
                "Videz choix_1 à choix_4, ou écrivez qcm dans la colonne type.",
            )
        )

    draft = QuestionDraft(
        kind=kind,
        statement=clean_sentence(get("enonce")),
        choices=choices if kind.has_choices else (),
        correct_choice=_parse_choice(get("reponse")) if kind.has_choices else None,
        answers=_split_answers(get("reponse")) if not kind.has_choices else (),
        strict_accents=strict_accents,
        explanation=clean_sentence(get("explication")),
        time_limit=time_limit,
    )
    errors += [
        RowProblem(_COLUMN_OF_PART[error.part], error.message, _find_fix(kind, error.part))
        for error in validate_draft(draft)
    ]
    if errors:
        return None, errors
    parsed = ParsedQuestion(
        draft=draft,
        external_id=get("id_externe"),
        level=level,
        topic=get("theme"),
        image=get("image"),
        audio=get("audio"),
        source=get("source"),
        source_url=get("url_source"),
        licence=get("licence"),
        attribution=get("attribution"),
        modified=modified,
    )
    return parsed, []


def _find_fix(kind: Kind, part: Part) -> str:
    if part is Part.CHOICES and kind is Kind.QCM_IMAGE:
        return _FIX_FOR_PICTURES
    if part is Part.ANSWERS and kind is Kind.ORDRE:
        return _FIX_FOR_ORDER
    return _FIX_OF_PART[part]


def _parse_flag(name: str, value: str, errors: list[RowProblem]) -> bool:
    if value.lower() not in ("", "oui", "non"):
        fix = "Écrivez oui ou non, ou laissez la case vide."
        errors.append(RowProblem(name, f"« {value[:20]} » n'est pas possible.", fix))
    return value.lower() == "oui"


def _parse_number(name: str, value: str, default: int, errors: list[RowProblem]) -> int:
    if not value:
        return default
    if not (value.isascii() and value.isdigit() and len(value) <= 4):
        fix = "Écrivez seulement un nombre, par exemple 20."
        errors.append(RowProblem(name, f"« {value[:20]} » n'est pas un nombre entier.", fix))
        return default
    return int(value)


def _parse_choice(value: str) -> int | None:
    return int(value) if value in ("1", "2", "3", "4") else None


def _split_answers(value: str) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(answer.strip() for answer in value.split(ANSWER_SEPARATOR))
