"""Bring corrected question files to a site that already has the questions.

A field changes only if it still has the value of the former file. What somebody corrected on
the site stays, and is reported.
"""

from dataclasses import dataclass, field, replace

from django.db import transaction

from apps.questions.domain import csv_file
from apps.questions.domain.csv_question import ParsedQuestion, parse_question
from apps.questions.models import MediaFile
from apps.questions.selectors import official_questions


@dataclass
class UpdateResult:
    updated: int = 0
    unchanged: int = 0
    # Identifiers of the questions that somebody changed on the site, or that are missing.
    kept: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def read_questions(data: bytes) -> dict[str, ParsedQuestion]:
    questions = {}
    for row in csv_file.read_rows(csv_file.decode(data)):
        parsed, errors = parse_question(row.values)
        if parsed is None or errors or row.errors:
            raise ValueError(f"Row {row.number}: {errors or row.errors}")
        questions[parsed.external_id] = parsed
    return questions


@transaction.atomic
def update_questions(before: bytes, after: bytes) -> UpdateResult:
    """Change the statement, the explanation and the image. Safe to run again."""
    former, result = read_questions(before), UpdateResult()
    images = {
        media.name.lower(): media
        for media in MediaFile.objects.filter(kind="image", is_shared=True)
    }
    for external_id, new in read_questions(after).items():
        old = former[external_id]
        question = (
            official_questions()
            .select_related("image", "source")
            .filter(external_id=external_id, source__name__iexact=new.source)
            .first()
        )
        if question is None:
            result.missing.append(external_id)
            continue
        image_name = question.image.name if question.image else ""
        current = (question.statement, question.explanation, image_name.lower())
        wanted = (new.draft.statement, new.draft.explanation, new.image.lower())
        expected = (old.draft.statement, old.draft.explanation, old.image.lower())
        if current == wanted:
            result.unchanged += 1
            continue
        if current != expected:
            result.kept.append(external_id)
            continue
        question.statement, question.explanation = wanted[:2]
        question.image = images[wanted[2]] if wanted[2] else None
        draft = replace(question.to_draft(), statement=question.statement)
        question.fingerprint = draft.fingerprint
        question.save(
            update_fields=["statement", "explanation", "image", "fingerprint", "updated_at"]
        )
        result.updated += 1
    return result
