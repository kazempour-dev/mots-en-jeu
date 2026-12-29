"""The complete correct sentence of a question, to read after the answer. Pure Python."""

import re
from dataclasses import dataclass

from apps.questions.domain.checking import check_text
from apps.questions.domain.drafts import Kind, QuestionDraft

_GAP = re.compile(r"_{2,}")
# « Complète avec un mot : … », only when the gap comes later.
_INSTRUCTION = re.compile(
    r"^(?:(?:Complète|Écris|Choisis|Conjugue|Accorde|Remplace|Transforme)\b"
    # « Mets un pull : … » is already the sentence.
    r"|Mets (?:«|le verbe|les verbes|au |à ))[^_]*?[ \u00a0]:[ \u00a0]"
)
# The verb to use, as in « Je ___ (aller) ».
_HINT_BEFORE = re.compile(r"\([^()_]+\)\s*$")
_HINT_AFTER = re.compile(r"^\s*\([^()_]+\)")
_START_OF_SENTENCE = re.compile(r"(?:^|[.!?…]\s+|[—–-]\s+|«\s*)$")


@dataclass(frozen=True)
class FullSentence:
    before: str
    answer: str
    after: str = ""

    def __str__(self) -> str:
        return self.before + self.answer + self.after


def complete(draft: QuestionDraft, given: str = "") -> FullSentence | None:
    """None when the statement is a question about words, without a gap to fill."""
    if draft.kind is Kind.ORDRE:
        return FullSentence("", draft.readable_solution)
    if len(_GAP.findall(draft.statement)) != 1 or draft.kind is Kind.QCM_IMAGE:
        return None
    before, after = _GAP.split(_INSTRUCTION.sub("", draft.statement))
    before, after = _HINT_BEFORE.sub("", before), _HINT_AFTER.sub("", after)
    answer = _choose_answer(draft, given)
    if _START_OF_SENTENCE.search(before):
        answer = answer[:1].upper() + answer[1:]
    if answer.endswith(("'", "’")):
        after = after.lstrip()
    if answer.endswith((".", "!", "?", "…")) and after.lstrip().startswith("."):
        after = after.lstrip().removeprefix(".")
    return FullSentence(before, answer, after)


def _choose_answer(draft: QuestionDraft, given: str) -> str:
    """The accepted answer closest to what the person wrote, else the first one."""
    if draft.kind is not Kind.TEXTE:
        return draft.readable_solution
    return max(
        draft.answers, key=lambda accepted: check_text(given, [accepted], strict_accents=False)
    )
