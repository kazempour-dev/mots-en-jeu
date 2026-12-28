"""Corrected files reach a site that already has the questions."""

import pytest

from apps.accounts.models import User
from apps.questions.models import Question
from apps.questions.services.imports import confirm_import, start_import
from apps.questions.services.updates import update_questions
from tests.factories import add_file, create_references, make_csv, make_image, make_row


@pytest.mark.django_db
def test_only_untouched_questions_change(admin_user: User) -> None:
    create_references()
    add_file(admin_user, "image", make_image(), name="image test")
    before = make_csv(
        *(make_row(id_externe=f"T-{n}", enonce=f"Complétez {n}") for n in range(1, 4))
    )
    after = make_csv(
        make_row(id_externe="T-1", enonce="Complète 1", image="image test"),
        make_row(id_externe="T-2", enonce="Complète 2"),
        make_row(id_externe="T-3", enonce="Complétez 3"),
    )
    job = start_import(file_name="test.csv", data=before, user=admin_user)
    confirm_import(job.pk, user=admin_user, publish=True)
    former = Question.objects.get(external_id="T-1").fingerprint
    Question.objects.filter(external_id="T-2").update(statement="Corrigé sur le site")

    result = update_questions(before, after)
    assert (result.updated, result.unchanged, result.kept) == (1, 1, ["T-2"])
    first = Question.objects.get(external_id="T-1")
    assert first.statement == "Complète 1"
    assert first.image and first.image.name == "image test"
    assert first.fingerprint != former
    assert first.status == "published"
    assert Question.objects.get(external_id="T-2").statement == "Corrigé sur le site"

    again = update_questions(before, after)
    assert (again.updated, again.unchanged) == (0, 2)
