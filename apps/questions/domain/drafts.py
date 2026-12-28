"""What makes a question valid, shared by the CSV import and the edit form."""

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum

MAX_CHOICES = 4
MAX_STATEMENT = 500
MAX_ANSWER = 200
MAX_EXPLANATION = 1000
MIN_TIME = 5
MAX_TIME = 120
MAX_WORDS = 30
DEFAULT_TIME = 20
ANSWER_SEPARATOR = "|"

_BLANKS = re.compile(r"[ \t\r\n]+")
_BEFORE_SIGN = re.compile(r" (?=[:;?!»])|(?<=«) ")


class Kind(StrEnum):
    QCM = "qcm"
    QCM_IMAGE = "qcm_image"
    TEXTE = "texte"
    ORDRE = "ordre"

    @property
    def has_choices(self) -> bool:
        return self in (Kind.QCM, Kind.QCM_IMAGE)


class Part(StrEnum):
    """The part of a question that an error is about."""

    STATEMENT = "statement"
    CHOICES = "choices"
    CORRECT_CHOICE = "correct_choice"
    ANSWERS = "answers"
    EXPLANATION = "explanation"
    TIME_LIMIT = "time_limit"


@dataclass(frozen=True)
class DraftError:
    part: Part
    message: str


@dataclass(frozen=True)
class QuestionDraft:
    kind: Kind
    statement: str
    # Choices keep their position, so an empty one in the middle is an error.
    # For `qcm_image`, they are the names of the pictures.
    choices: tuple[str, ...] = ()
    correct_choice: int | None = None
    # Accepted answers for `texte`, words in the right order for `ordre`.
    answers: tuple[str, ...] = ()
    strict_accents: bool = False
    explanation: str = ""
    time_limit: int = DEFAULT_TIME

    @property
    def solution(self) -> str:
        """The answer in the notation of the `reponse` CSV column."""
        if self.kind.has_choices:
            return str(self.correct_choice)
        return ANSWER_SEPARATOR.join(self.answers)

    @property
    def readable_solution(self) -> str:
        """The answer as a reader expects to see it."""
        if self.kind.has_choices and self.correct_choice:
            return self.choices[self.correct_choice - 1]
        return (" " if self.kind is Kind.ORDRE else " ou ").join(self.answers)

    @property
    def sorted_words(self) -> str:
        """The words of an `ordre` question without their order, to tell such questions apart."""
        return " / ".join(sorted(self.answers, key=str.lower))

    @property
    def fingerprint(self) -> str:
        """Identical for two questions with the same type, statement and answer."""
        parts = [self.kind, *(" ".join(text.split()) for text in (self.statement, self.solution))]
        return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def clean_text(value: str) -> str:
    """Normalise accents and ordinary blanks, but keep French non-breaking spaces."""
    text = _BLANKS.sub(" ", unicodedata.normalize("NFC", value))
    return "".join(char for char in text if unicodedata.category(char) != "Cc").strip()


def clean_sentence(value: str) -> str:
    """Also keep « : », « ? » and the quotes on the same line as their word."""
    return _BEFORE_SIGN.sub("\u00a0", clean_text(value))


def validate_draft(draft: QuestionDraft) -> list[DraftError]:
    errors = [*_validate_common(draft)]
    match draft.kind:
        case Kind.QCM:
            errors += _validate_qcm(draft)
        case Kind.QCM_IMAGE:
            errors += _validate_qcm(draft, minimum=MAX_CHOICES)
        case Kind.TEXTE:
            errors += _validate_answers(draft, minimum=1, name="réponse acceptée")
        case Kind.ORDRE:
            errors += _validate_answers(draft, minimum=2, name="mot")
            if len(draft.answers) > MAX_WORDS:
                errors.append(DraftError(Part.ANSWERS, f"Maximum {MAX_WORDS} mots."))
            if not errors and len(set(draft.answers)) < 2:
                errors.append(DraftError(Part.ANSWERS, "Les mots doivent être différents."))
    return errors


def _validate_common(draft: QuestionDraft) -> list[DraftError]:
    errors = []
    if not draft.statement:
        errors.append(DraftError(Part.STATEMENT, "L'énoncé est obligatoire."))
    if len(draft.statement) > MAX_STATEMENT:
        errors.append(DraftError(Part.STATEMENT, f"Maximum {MAX_STATEMENT} caractères."))
    if len(draft.explanation) > MAX_EXPLANATION:
        errors.append(DraftError(Part.EXPLANATION, f"Maximum {MAX_EXPLANATION} caractères."))
    if not MIN_TIME <= draft.time_limit <= MAX_TIME:
        errors.append(
            DraftError(Part.TIME_LIMIT, f"La durée va de {MIN_TIME} à {MAX_TIME} secondes.")
        )
    return errors


def _validate_qcm(draft: QuestionDraft, *, minimum: int = 2) -> list[DraftError]:
    filled = [choice for choice in draft.choices if choice]
    errors = []
    if not minimum <= len(filled) <= MAX_CHOICES:
        needed = "4 images" if draft.kind is Kind.QCM_IMAGE else f"de 2 à {MAX_CHOICES} choix"
        errors.append(DraftError(Part.CHOICES, f"Il faut {needed}."))
    elif any(draft.choices[len(filled) :]):
        errors.append(DraftError(Part.CHOICES, "Remplissez les choix dans l'ordre, sans trou."))
    if len(set(filled)) < len(filled):
        errors.append(DraftError(Part.CHOICES, "Deux choix sont identiques."))
    if any(len(choice) > MAX_ANSWER for choice in filled):
        errors.append(DraftError(Part.CHOICES, f"Maximum {MAX_ANSWER} caractères par choix."))
    if draft.correct_choice is None or not 1 <= draft.correct_choice <= len(filled):
        errors.append(
            DraftError(Part.CORRECT_CHOICE, "Indiquez le numéro d'un choix qui est rempli.")
        )
    return errors


def _validate_answers(draft: QuestionDraft, *, minimum: int, name: str) -> list[DraftError]:
    errors = []
    if len(draft.answers) < minimum:
        errors.append(DraftError(Part.ANSWERS, f"Il faut au moins {minimum} {name}(s)."))
    if not all(draft.answers):
        errors.append(DraftError(Part.ANSWERS, f"Un élément « {name} » est vide."))
    if any(len(answer) > MAX_ANSWER for answer in draft.answers):
        errors.append(DraftError(Part.ANSWERS, f"Maximum {MAX_ANSWER} caractères par {name}."))
    if any(ANSWER_SEPARATOR in answer for answer in draft.answers):
        errors.append(DraftError(Part.ANSWERS, "La barre verticale « | » n'est pas autorisée."))
    return errors
