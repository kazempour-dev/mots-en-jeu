"""One practice run, kept only in the browser session."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from fractions import Fraction

from apps.questions.domain.checking import check_choice, check_order, check_text
from apps.questions.domain.drafts import MAX_ANSWER, Kind, QuestionDraft, clean_text
from apps.questions.domain.word_order import arrange


@dataclass
class Run:
    level: str
    questions: list[int]
    # Index of the question on the screen. Equal to the number of questions at the end.
    current: int = 0
    # One quality for each answered question.
    qualities: list[float] = field(default_factory=list)
    # What the student answered to the current question, as text.
    answer: str = ""
    # Shuffled words of the current `ordre` question.
    words: list[str] = field(default_factory=list)
    # Tells one practice from the next, for a browser that keeps the results.
    mark: str = ""

    @property
    def is_finished(self) -> bool:
        return self.current >= len(self.questions)

    @property
    def is_answered(self) -> bool:
        return len(self.qualities) > self.current

    @property
    def number(self) -> int:
        return self.current + 1

    @property
    def mistakes(self) -> list[int]:
        """Questions to try again, including those with an accent mistake."""
        pairs = zip(self.questions, self.qualities, strict=False)
        return [question for question, quality in pairs if quality < 1]

    def save_answer(self, given: "Given") -> None:
        self.answer = given.text
        self.qualities.append(float(given.quality))

    def go_on(self) -> None:
        self.current += 1
        self.answer = ""
        self.words = []

    def stop(self) -> None:
        """« Terminer maintenant »: the result counts only what was answered."""
        del self.questions[len(self.qualities) :]
        self.current = len(self.questions)

    def drop_current(self) -> None:
        """Forget a question that was archived in the meantime."""
        del self.questions[self.current]
        del self.qualities[self.current :]
        self.answer = ""
        self.words = []


@dataclass(frozen=True)
class Given:
    text: str
    quality: Fraction


def read_answer(raw: str, draft: QuestionDraft, words: Sequence[str]) -> Given | None:
    """Check what the form sent. None means that it is empty or impossible."""
    match draft.kind:
        case Kind.QCM | Kind.QCM_IMAGE:
            place = _read_place(raw)
            if place is None or place > len(draft.choices):
                return None
            quality = check_choice(place, draft.correct_choice or 0)
            return Given(draft.choices[place - 1], quality)
        case Kind.TEXTE:
            text = clean_text(raw)
            if not text or len(text) > MAX_ANSWER:
                return None
            return Given(text, check_text(text, draft.answers, strict_accents=draft.strict_accents))
        case Kind.ORDRE:
            places = [_read_place(part) for part in raw.split(",")]
            sentence = arrange(words, [place or 0 for place in places])
            if sentence is None:
                return None
            return Given(" ".join(sentence), check_order(sentence, draft.answers))


def _read_place(raw: str) -> int | None:
    is_number = raw.isascii() and raw.isdecimal() and len(raw) <= 2
    return int(raw) if is_number and int(raw) > 0 else None
