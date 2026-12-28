"""The only way from the community to a class: a teacher who has seen the answer."""

from django.conf import settings
from django.db import transaction
from django.urls import reverse

from apps.accounts.models import User
from apps.community.domain.rules import LICENCE
from apps.community.models import Item
from apps.core.errors import BusinessError
from apps.questions.models import (
    AcceptedAnswer,
    Choice,
    Collection,
    Question,
    Source,
    Status,
)
from apps.questions.services.questions import apply_draft, build_answers, build_choices
from apps.quizzes.models import Quiz
from apps.quizzes.selectors import editable_quizzes
from apps.quizzes.services import add_questions

SOURCE = "Communauté"


@transaction.atomic
def add_to_quiz(item_id: int, *, number: int, quiz: Quiz, teacher: User) -> None:
    """Add a copy of the version that the teacher has on the screen. The copy never changes."""
    if not teacher.is_teacher or not editable_quizzes(teacher).filter(pk=quiz.pk).exists():
        raise BusinessError("Choisissez un de vos quiz.")
    # The copy belongs to the owner of the quiz, who may be a colleague of an administrator.
    if quiz.owner_id != teacher.pk:
        raise BusinessError("Choisissez un de vos quiz.")
    item = Item.objects.select_for_update().filter(pk=item_id, hidden_at=None).first()
    if item is None or item.current is None or not item.content.is_question:
        raise BusinessError("Cette question n'est plus visible.")
    if item.current.number != number:
        raise BusinessError("Cette question vient de changer. Relisez-la avant de l'ajouter.")
    if not add_questions(quiz, [_freeze(item, teacher).pk]):
        raise BusinessError("Cette question est déjà dans ce quiz.")


def _freeze(item: Item, teacher: User) -> Question:
    """Reuse the copy of the same version, if this teacher already has it."""
    assert item.current is not None  # noqa: S101 - checked by the caller
    source, _ = Source.objects.get_or_create(
        name=SOURCE,
        defaults={
            "default_licence": LICENCE,
            "default_attribution": "Membres de la communauté",
            "url": settings.PUBLIC_BASE_URL,
        },
    )
    external_id = f"communaute-{item.pk}-{item.current.number}"
    existing = Question.objects.filter(owner=teacher, source=source, external_id=external_id)
    if question := existing.first():
        return question
    content = item.content
    address = reverse("community:item", args=[item.pk])
    question = Question(
        collection=Collection.COMMUNITY,
        owner=teacher,
        external_id=external_id,
        level=content.level,
        topic=content.topic,
        image=content.chosen_image,
        source=source,
        licence=LICENCE,
        # Without the name of the author, which must disappear with the account. The page has it.
        attribution=f"Contribution {item.pk} de la communauté, version {item.current.number}",
        source_url=settings.PUBLIC_BASE_URL + address,
        status=Status.PUBLISHED,
        last_editor=teacher,
    )
    draft = content.to_draft()
    apply_draft(question, draft)
    question.save()
    Choice.objects.bulk_create(build_choices(question, draft, content.picture_choices))
    AcceptedAnswer.objects.bulk_create(build_answers(question, draft))
    return question
