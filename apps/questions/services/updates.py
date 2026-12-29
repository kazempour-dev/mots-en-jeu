"""Bring corrected question files to a site that already has the questions.

A question changes only if it still has the values of the former file. What somebody corrected
on the site stays, and is reported.
"""

from dataclasses import dataclass, field, replace

from django.db import transaction

from apps.questions.domain import csv_file
from apps.questions.domain.csv_question import ParsedQuestion, parse_question
from apps.questions.domain.drafts import Kind, QuestionDraft
from apps.questions.models import AcceptedAnswer, Choice, MediaFile
from apps.questions.selectors import official_questions
from apps.questions.services.questions import apply_draft, build_answers, build_choices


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
    """Change the texts, the choices, the accepted answers and the image. Safe to run again.

    The games already played keep their own copy, and the level and the topic never change here.
    """
    former, result = read_questions(before), UpdateResult()
    images = {
        media.name.lower(): media
        for media in MediaFile.objects.filter(kind="image", is_shared=True)
    }
    for external_id, new in read_questions(after).items():
        old = former[external_id]
        if new.draft.kind is not old.draft.kind:
            raise ValueError(f"{external_id}: the type of a question cannot change.")
        if new.draft.kind is Kind.QCM_IMAGE and new.draft.choices != old.draft.choices:
            raise ValueError(f"{external_id}: correct the pictures on the site.")
        question = (
            official_questions()
            .select_related("image", "source")
            .prefetch_related("choices", "accepted_answers")
            .filter(external_id=external_id, source__name__iexact=new.source)
            .first()
        )
        if question is None:
            result.missing.append(external_id)
            continue
        image_name = question.image.name if question.image else ""
        current = (_comparable(question.to_draft()), image_name.lower())
        wanted = (_comparable(new.draft), new.image.lower())
        if current == wanted:
            result.unchanged += 1
            continue
        if current != (_comparable(old.draft), old.image.lower()):
            result.kept.append(external_id)
            continue
        apply_draft(question, new.draft)
        question.image = images[new.image.lower()] if new.image else None
        question.save()
        if new.draft.kind is not Kind.QCM_IMAGE and new.draft.choices != old.draft.choices:
            question.choices.all().delete()
            Choice.objects.bulk_create(build_choices(question, new.draft))
        if new.draft.answers != old.draft.answers:
            question.accepted_answers.all().delete()
            AcceptedAnswer.objects.bulk_create(build_answers(question, new.draft))
        result.updated += 1
    return result


def _comparable(draft: QuestionDraft) -> QuestionDraft:
    """The site shows a picture under its label, the file under its name: they are not compared."""
    if draft.kind is Kind.QCM_IMAGE:
        return replace(draft, choices=())
    return replace(draft, choices=tuple(text for text in draft.choices if text))
