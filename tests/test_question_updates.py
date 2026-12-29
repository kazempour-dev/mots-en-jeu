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


def bring(user: User, data: bytes) -> None:
    job = start_import(file_name="test.csv", data=data, user=user)
    confirm_import(job.pk, user=user, publish=True)


@pytest.mark.django_db
def test_choices_and_answers_change_too(admin_user: User) -> None:
    create_references()
    text = {"type": "texte", "choix_1": "", "choix_2": "", "enonce": "Le mot ___"}
    before = make_csv(
        make_row(id_externe="T-1", choix_3="Choix C"),
        make_row(id_externe="T-2", **text, reponse="un"),
        make_row(id_externe="T-3", enonce="Question test 3"),
    )
    after = make_csv(
        make_row(id_externe="T-1", choix_1="Choix D", choix_3="Choix C"),
        make_row(id_externe="T-2", **text, reponse="un|deux"),
        make_row(id_externe="T-3", enonce="Question test 3", choix_1="Choix D"),
    )
    bring(admin_user, before)
    questions = {one.external_id: one for one in Question.objects.exclude(external_id="")}
    questions["T-3"].choices.filter(position=1).update(text="Corrigé sur le site")

    result = update_questions(before, after)
    assert (result.updated, result.kept) == (2, ["T-3"])
    first = Question.objects.get(external_id="T-1")
    # The same question, so the finished games and the reports still find it.
    assert first.pk == questions["T-1"].pk
    assert first.to_draft().choices[:3] == ("Choix D", "Choix B", "Choix C")
    assert first.to_draft().correct_choice == 2
    assert Question.objects.get(external_id="T-2").to_draft().answers == ("un", "deux")
    assert "Corrigé sur le site" in Question.objects.get(external_id="T-3").to_draft().choices
    assert update_questions(before, after).updated == 0


@pytest.mark.django_db
def test_the_type_never_changes(admin_user: User) -> None:
    create_references()
    before = make_csv(make_row(id_externe="T-1"))
    text = make_row(id_externe="T-1", type="texte", choix_1="", choix_2="", reponse="un")
    with pytest.raises(ValueError, match="type"):
        update_questions(before, make_csv(text))
