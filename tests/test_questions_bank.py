from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.test import Client

from apps.accounts.models import User
from apps.questions.domain.drafts import Kind
from apps.questions.models import Choice, ErrorReport, Question, Source, Status, Topic
from tests.factories import make_question

pytestmark = pytest.mark.django_db


def question_form(**changes: Any) -> dict[str, Any]:
    return {
        "level": "A1",
        "topic": Topic.objects.get(name="Articles").pk,
        "statement": "Question test 1",
        "choice_1": "Choix A",
        "choice_2": "Choix B",
        "correct_choice": 2,
        "explanation": "",
        "time_limit": 20,
        "source": Source.objects.get().pk,
    } | changes


def test_teacher_creates_and_edits_a_question(teacher_client: Client, teacher: User) -> None:
    response = teacher_client.post("/questions/nouvelle/qcm/", question_form(), follow=True)
    assert "La question est enregistrée." in response.text
    question = Question.objects.get()
    assert (question.status, question.last_editor) == (Status.TO_CHECK, teacher)
    assert question.licence == Source.objects.get().default_licence
    assert [choice.is_correct for choice in question.choices.all()] == [False, True]

    url = f"/questions/{question.pk}/modifier/"
    assert 'value="Choix B"' in teacher_client.get(url).text
    form = question_form(choice_3="Choix C", correct_choice=3)
    teacher_client.post(url, form | {"publish": ""})
    question.refresh_from_db()
    assert question.status == Status.PUBLISHED
    assert question.to_draft().correct_choice == 3


@pytest.mark.parametrize("kind", ["texte", "ordre"])
def test_answers_are_written_one_per_line(teacher_client: Client, kind: str) -> None:
    form = question_form(answers="Il \r\n\r\ndort.", strict_accents="on")
    teacher_client.post(f"/questions/nouvelle/{kind}/", form)
    question = Question.objects.get()
    assert question.to_draft().answers == ("Il", "dort.")
    assert question.strict_accents == (kind == "texte")
    assert "Il\ndort.</textarea>" in teacher_client.get(f"/questions/{question.pk}/modifier/").text


def test_preview_saves_nothing(teacher_client: Client, teacher: User) -> None:
    form = question_form(statement="Nouvel énoncé test") | {"preview": ""}
    page = teacher_client.post("/questions/nouvelle/qcm/", form).text
    assert "Aperçu – pas encore enregistré" in page
    assert "✓ Bonne réponse" in page
    assert not Question.objects.exists()

    question = make_question(teacher, private=True)
    teacher_client.post(f"/questions/{question.pk}/modifier/", form)
    question.refresh_from_db()
    assert question.statement == "Question test 1"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"statement": ""}, "Ce champ est obligatoire."),
        ({"choice_2": ""}, "Il faut de 2 à 4 choix."),
        ({"correct_choice": 4}, "Indiquez le numéro d&#x27;un choix qui est rempli."),
        ({"time_limit": 500}, "La durée va de 5 à 120 secondes."),
        ({"source_url": "https://example.test/"}, "laisser vide pour un contenu original"),
    ],
)
def test_form_errors(teacher_client: Client, changes: dict[str, Any], message: str) -> None:
    response = teacher_client.post("/questions/nouvelle/qcm/", question_form(**changes))
    assert response.status_code == 200
    assert message in response.text
    assert not Question.objects.exists()


def test_external_source_requires_an_address(teacher_client: Client) -> None:
    original_form = question_form()
    source = Source.objects.create(name="Externe", default_licence="L", default_attribution="A")
    url = "/questions/nouvelle/qcm/"
    form = original_form | {"source": source.pk}
    refused = teacher_client.post(url, form)
    assert "Obligatoire pour une source externe." in refused.text
    teacher_client.post(url, form | {"source_url": "https://example.test/"})
    assert Question.objects.get().attribution == "A"


def test_inactive_topic_stays_only_on_its_questions(teacher_client: Client, teacher: User) -> None:
    question = make_question(teacher, private=True)
    Topic.objects.filter(name="Articles").update(is_active=False)
    refused = teacher_client.post("/questions/nouvelle/qcm/", question_form())
    assert "Ce thème est inactif" in refused.text
    accepted = teacher_client.post(f"/questions/{question.pk}/modifier/", question_form())
    assert accepted.status_code == 302


def test_filters(teacher_client: Client, teacher: User) -> None:
    make_question(teacher, private=True, statement="Test visible", choices=("Zèbre", "B"))
    make_question(teacher, private=True, statement="Test archivé", status=Status.ARCHIVED)
    make_question(
        teacher, private=True, statement="Test écrit", kind=Kind.TEXTE, choices=(), answers=("a",)
    )

    def shown(query: str) -> list[str]:
        page = teacher_client.get(f"/questions/?{query}").text
        return [name for name in ("visible", "archivé", "écrit") if f"Test {name}</a>" in page]

    assert shown("") == ["visible", "écrit"]
    assert shown("text=zèbre") == ["visible"]
    assert shown("status=archived") == ["archivé"]
    assert shown("type=texte&level=A1") == ["écrit"]
    assert shown("level=B1") == []
    topic = Topic.objects.get(name="Articles").pk
    assert shown(f"topic={topic}&source={Source.objects.get().pk}") == ["visible", "écrit"]
    assert shown("topic=abc&level=zz") == ["visible", "écrit"]


def test_pages_keep_the_filters(teacher_client: Client, teacher: User) -> None:
    for number in range(51):
        make_question(teacher, private=True, statement=f"Question test {number}")
    page = teacher_client.get("/questions/?level=A1").text
    assert "Page 1 sur 2" in page
    assert "level=A1&amp;page=2" in page


def test_group_publication_skips_incomplete_questions(
    teacher_client: Client, teacher: User
) -> None:
    complete = make_question(teacher, private=True)
    broken = make_question(teacher, private=True, statement="Question test 2")
    Choice.objects.filter(question=broken).delete()
    response = teacher_client.post(
        "/questions/statut/",
        {"question": [complete.pk, broken.pk], "publish": "", "next": "/questions/?level=A1"},
        follow=True,
    )
    assert response.redirect_chain[0][0] == "/questions/?level=A1"
    assert "Questions prêtes à jouer : 1." in response.text
    assert "Questions incomplètes, laissées « À vérifier » : 1." in response.text
    assert Question.objects.get(status=Status.PUBLISHED) == complete


def test_archive_and_restore(teacher_client: Client, teacher: User) -> None:
    question = make_question(teacher, private=True, status=Status.PUBLISHED)
    for action, expected in (("archive", Status.ARCHIVED), ("restore", Status.TO_CHECK)):
        teacher_client.post("/questions/statut/", {"question": question.pk, action: ""})
        question.refresh_from_db()
        assert question.status == expected


def test_status_change_never_redirects_elsewhere(teacher_client: Client) -> None:
    data = {"publish": "", "next": "https://example.org/"}
    response = teacher_client.post("/questions/statut/", data)
    assert response.headers["Location"] == "/questions/"


@pytest.mark.parametrize("action", ["correct", "archive", "dismiss"])
def test_error_report_is_closed_in_one_step(
    teacher_client: Client, teacher: User, action: str
) -> None:
    question = make_question(teacher, private=True)
    teacher_client.post(f"/questions/{question.pk}/signaler/", {"comment": "Erreur test"})
    report = ErrorReport.objects.get()
    assert "Erreur test" in teacher_client.get("/questions/signalements/").text
    assert "Erreur test" in teacher_client.get(f"/questions/{question.pk}/modifier/").text

    if action == "correct":
        teacher_client.post(f"/questions/{question.pk}/modifier/", question_form())
    elif action == "archive":
        teacher_client.post("/questions/statut/", {"question": question.pk, "archive": ""})
    else:
        teacher_client.post(f"/questions/signalements/{report.pk}/classer/")
    report.refresh_from_db()
    assert report.closed_by == teacher
    assert "Aucune erreur signalée" in teacher_client.get("/questions/signalements/").text


def test_too_long_report_is_refused(teacher_client: Client, teacher: User) -> None:
    question = make_question(teacher, private=True)
    url = f"/questions/{question.pk}/signaler/"
    assert "trop long" in teacher_client.post(url, {"comment": "x" * 501}, follow=True).text
    assert not ErrorReport.objects.exists()


def test_credits_page(client: Client, teacher: User) -> None:
    assert "Aucune question n'est encore publiée" in client.get("/sources-et-licences/").text
    make_question(teacher, status=Status.PUBLISHED)
    external = make_question(teacher, statement="Question test 2", status=Status.PUBLISHED)
    source = Source.objects.create(name="Externe", default_licence="L", default_attribution="A")
    Question.objects.filter(pk=external.pk).update(
        source=source, source_url="https://example.test/page", modified=True
    )
    page = client.get("/sources-et-licences/").text
    assert "intelligence artificielle" in page
    assert "Création originale" in page
    assert "https://example.test/page" in page
    assert "contenu modifié" in page


@pytest.mark.parametrize(
    "changes",
    [
        {"status": Status.PUBLISHED, "licence": ""},
        {"time_limit": 4},
        {"level": "C2"},
        {"status": "autre"},
    ],
)
def test_database_refuses_invalid_questions(teacher: User, changes: dict[str, Any]) -> None:
    question = make_question(teacher, private=True)
    with pytest.raises(IntegrityError), transaction.atomic():
        Question.objects.filter(pk=question.pk).update(**changes)


def test_database_refuses_two_correct_choices(teacher: User) -> None:
    question = make_question(teacher, private=True)
    with pytest.raises(IntegrityError), transaction.atomic():
        question.choices.update(is_correct=True)


@pytest.mark.parametrize(
    ("slug", "form"),
    [
        ("themes", {"name": "Thème  test", "is_active": "on"}),
        ("sources", {"name": "Source test", "default_licence": "L", "default_attribution": "A"}),
    ],
)
def test_administrator_manages_references(
    admin_client: Client, slug: str, form: dict[str, str]
) -> None:
    url = f"/administration/{slug}/"
    model = Topic if slug == "themes" else Source
    admin_client.post(url, form)
    item = model.objects.get(name=" ".join(form["name"].split()))

    again = admin_client.post(url, form | {"name": form["name"].upper()})
    assert "existe déjà" in again.text
    admin_client.post(f"{url}{item.pk}/", form | {"name": "Renommé"})
    assert "Renommé" in admin_client.get(url).text
    assert "définitive" in admin_client.get(f"{url}{item.pk}/supprimer/").text
    admin_client.post(f"{url}{item.pk}/supprimer/")
    assert not model.objects.filter(pk=item.pk).exists()


def test_used_references_cannot_be_deleted(admin_client: Client, admin_user: User) -> None:
    question = make_question(admin_user)
    for slug, pk in (("themes", question.topic_id), ("sources", question.source_id)):
        url = f"/administration/{slug}/{pk}/supprimer/"
        assert "utilisé" in admin_client.post(url, follow=True).text
    assert Question.objects.filter(pk=question.pk).exists()
