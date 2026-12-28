from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.questions.domain.drafts import Kind, QuestionDraft, validate_draft
from apps.questions.models import (
    AcceptedAnswer,
    Choice,
    Collection,
    ErrorReport,
    MediaFile,
    Question,
    Source,
    Status,
    Topic,
)
from apps.questions.selectors import (
    editable_questions,
    list_open_reports,
    questions_with_content,
)


@dataclass(frozen=True)
class PublicationResult:
    published: int
    refused: int


@transaction.atomic
def save_question(
    question: Question,
    draft: QuestionDraft,
    *,
    editor: User,
    pictures: Sequence[MediaFile] = (),
    publish: bool = False,
) -> None:
    """Save a question already checked by its form, and close its error reports.

    `pictures` are the four choices of a `qcm_image` question.
    """
    if question.pk is None:
        give_owner(question, editor)
    apply_draft(question, draft)
    question.last_editor = editor
    if publish:
        question.status = Status.PUBLISHED
    question.save()
    question.choices.all().delete()
    question.accepted_answers.all().delete()
    Choice.objects.bulk_create(build_choices(question, draft, pictures))
    AcceptedAnswer.objects.bulk_create(build_answers(question, draft))
    _close_reports(ErrorReport.objects.filter(question=question), editor)


def give_owner(question: Question, author: User) -> None:
    """Questions of administrators are official. Those of a teacher are private."""
    question.collection = Collection.OFFICIAL if author.is_admin else Collection.TEACHER
    question.owner = None if author.is_admin else author


def apply_draft(question: Question, draft: QuestionDraft) -> None:
    question.type = draft.kind.value
    question.statement = draft.statement
    question.strict_accents = draft.strict_accents
    question.explanation = draft.explanation
    question.time_limit = draft.time_limit
    question.fingerprint = draft.fingerprint


def build_choices(
    question: Question, draft: QuestionDraft, pictures: Sequence[MediaFile] = ()
) -> list[Choice]:
    if draft.kind is Kind.QCM_IMAGE:
        return [
            Choice(
                question=question,
                position=position,
                text=picture.label,
                image=picture,
                is_correct=position == draft.correct_choice,
            )
            for position, picture in enumerate(pictures, start=1)
        ]
    return [
        Choice(
            question=question,
            position=position,
            text=text,
            is_correct=position == draft.correct_choice,
        )
        for position, text in enumerate(draft.choices, start=1)
        if text
    ]


def build_answers(question: Question, draft: QuestionDraft) -> list[AcceptedAnswer]:
    return [
        AcceptedAnswer(question=question, position=position, text=text)
        for position, text in enumerate(draft.answers, start=1)
    ]


@transaction.atomic
def publish_questions(ids: Iterable[int], *, editor: User) -> PublicationResult:
    """Publish complete questions and leave the others as they are."""
    questions = (
        questions_with_content()
        .filter(pk__in=editable_questions(editor).filter(pk__in=ids))
        .exclude(status=Status.PUBLISHED)
    )
    complete = [question.pk for question in questions if _is_complete(question)]
    _set_status(complete, Status.PUBLISHED, editor)
    return PublicationResult(published=len(complete), refused=len(questions) - len(complete))


@transaction.atomic
def archive_questions(ids: Iterable[int], *, editor: User) -> int:
    """Archive questions. Their error reports no longer matter, so they are closed."""
    ids = list(editable_questions(editor).filter(pk__in=ids).values_list("pk", flat=True))
    _close_reports(ErrorReport.objects.filter(question__in=ids), editor)
    return _set_status(ids, Status.ARCHIVED, editor)


def restore_question(question_id: int, *, editor: User) -> None:
    _set_status(editable_questions(editor).filter(pk=question_id), Status.TO_CHECK, editor)


def report_error(question: Question, comment: str) -> None:
    ErrorReport.objects.create(question=question, comment=comment)


def dismiss_report(report_id: int, *, editor: User) -> None:
    _close_reports(list_open_reports(editor).filter(pk=report_id), editor)


def delete_topic(topic: Topic) -> None:
    if topic.question_set.exists():
        raise BusinessError("Ce thème est utilisé par des questions. Vous pouvez le désactiver.")
    topic.delete()


def delete_source(source: Source) -> None:
    if source.question_set.exists():
        raise BusinessError("Cette source est utilisée par des questions.")
    source.delete()


def _is_complete(question: Question) -> bool:
    has_rights = bool(question.licence and question.attribution)
    return has_rights and not validate_draft(question.to_draft())


def _set_status(ids: Any, status: Status, editor: User) -> int:
    return (
        Question.objects.filter(pk__in=ids)
        .exclude(status=status)
        .update(status=status, last_editor=editor, updated_at=timezone.now())
    )


def _close_reports(reports: QuerySet[ErrorReport], editor: User) -> None:
    reports.filter(closed_at=None).update(closed_at=timezone.now(), closed_by=editor)
