from datetime import timedelta
from functools import partial

import pytest
from django.db import connection
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.questions.domain import csv_file
from apps.questions.domain.csv_example import COLUMN_GROUPS, EXAMPLES
from apps.questions.domain.csv_question import parse_question
from apps.questions.domain.drafts import Kind
from apps.questions.models import ImportJob, MediaFile, Question, Source, Status, Topic
from apps.questions.services import imports
from apps.questions.services.imports import erase_expired_previews
from apps.questions.services.pictures import read_catalogue
from tests.factories import create_references, make_csv, make_question, make_row, make_upload
from tests.test_accounts_users import run_together

pytestmark = pytest.mark.django_db

UPLOAD_URL = "/questions/importer/"


def send(client: Client, *rows: dict[str, str]) -> str:
    """Upload a file and return the address of its preview."""
    upload = make_upload("test.csv", make_csv(*rows))
    response = client.post(UPLOAD_URL, {"file": upload})
    assert response.status_code == 302, response.text
    return response.headers["Location"]


def test_full_import(admin_client: Client) -> None:
    ordre = {"type": "ordre", "choix_1": "", "choix_2": "", "enonce": "Remets"}
    url = send(
        admin_client,
        make_row(id_externe="T-1", duree="45", accents_stricts="non", explication="Parce que."),
        make_row(**ordre, reponse="Il|dort."),
        make_row(**ordre, reponse="Elle|dort."),
        make_row(enonce="Question test 2", theme="Inconnu"),
        make_row(),
    )
    preview = admin_client.get(url).text
    assert "<strong>3</strong> lignes valables" in preview
    assert "<strong>1</strong> erreur" in preview
    assert "<strong>1</strong> doublon" in preview
    assert "Ligne 5" in preview
    assert "« Inconnu » n&#x27;est pas un thème du site." in preview
    assert "Recopiez un nom affiché dans la page d&#x27;import." in preview
    assert "identique à la ligne 2" in preview
    assert not Question.objects.exists()

    summary = admin_client.post(f"{url}confirmer/", {"publish": "on"}, follow=True).text
    assert "<strong>3</strong> questions ajoutées, statut «\u00a0Publiée\u00a0»" in summary
    assert "<strong>2</strong> lignes refusées" in summary
    question = Question.objects.get(external_id="T-1")
    assert (question.status, question.time_limit) == (Status.PUBLISHED, 45)
    assert question.to_draft().readable_solution == "Choix B"
    assert ImportJob.objects.get().content == ""

    rejected = admin_client.get(f"{url}refus.csv")
    rows = csv_file.read_rows(csv_file.decode(rejected.content))
    assert [row.values["ligne"] for row in rows] == ["5", "6"]
    assert "Inconnu" in rows[0].values["motif"]


def test_corrected_rejected_file_can_be_sent_back(admin_client: Client) -> None:
    url = send(admin_client, make_row(theme="Inconnu"))
    content = admin_client.get(f"{url}refus.csv").content.replace(b"Inconnu", b"Articles")
    upload = make_upload("corrige.csv", content)
    preview = admin_client.post(UPLOAD_URL, {"file": upload}, follow=True).text
    assert "<strong>1</strong> ligne valable" in preview


def test_confirming_twice_imports_once(admin_client: Client) -> None:
    url = send(admin_client, make_row())
    for _ in range(2):
        admin_client.post(f"{url}confirmer/")
    assert Question.objects.get().status == Status.TO_CHECK


def test_teacher_imports_private_questions(teacher_client: Client, teacher: User) -> None:
    make_question(teacher, status=Status.PUBLISHED)
    # The official bank has the same question, but the preview does not reveal it.
    url = send(teacher_client, make_row())
    assert "Prêtes à jouer tout de suite" in teacher_client.get(url).text
    teacher_client.post(f"{url}confirmer/", {"publish": "on"})
    question = Question.objects.get(owner=teacher)
    assert (question.collection, question.status) == ("teacher", Status.PUBLISHED)


def test_import_belongs_to_its_user(admin_client: Client, teacher_client: Client) -> None:
    url = send(admin_client, make_row())
    assert teacher_client.get(url).status_code == 404
    assert teacher_client.get(f"{url}refus.csv").status_code == 404
    assert teacher_client.post(f"{url}confirmer/").status_code == 404


def test_duplicates_of_the_bank(admin_client: Client, admin_user: User) -> None:
    question = make_question(admin_user, status=Status.ARCHIVED)
    Question.objects.filter(pk=question.pk).update(external_id="T-1")
    preview = admin_client.get(
        send(
            admin_client,
            make_row(),
            make_row(enonce="Question test 2", id_externe="T-1"),
            make_row(enonce="Question test 3", id_externe="T-3"),
            make_row(enonce="Question test 4", id_externe="T-3"),
        )
    ).text
    assert "identique à une question déjà enregistrée" in preview
    assert "id_externe déjà utilisé" in preview
    assert "même id_externe que la ligne 4" in preview
    assert "<strong>1</strong> ligne valable" in preview


def test_references_are_checked(admin_user: User) -> None:
    Source.objects.create(name="Externe", default_licence="L", default_attribution="A")
    Topic.objects.create(name="Fermé", is_active=False)
    media = MediaFile.objects.create(
        kind="image",
        name="Photo.png",
        alternative_text="Test",
        size=1,
        content_hash="x",
        is_shared=True,
    )
    rows = [
        make_row(theme="Fermé"),
        make_row(source="Inconnue"),
        make_row(source="externe"),
        make_row(source="Externe", url_source="pas une adresse"),
        make_row(source="Externe", url_source="javascript:alert(1)"),
        make_row(url_source="https://example.test/"),
        make_row(audio="Photo.png"),
        make_row(id_externe="x" * 65),
        make_row(source="Externe", url_source="https://example.test/", image="photo.PNG"),
    ]
    analysis = imports.analyse(csv_file.decode(make_csv(*rows)), admin_user)
    reasons = [item.reasons[0].column for item in analysis.errors]
    assert reasons == [
        "theme",
        "source",
        "url_source",
        "url_source",
        "url_source",
        "url_source",
        "audio",
        "id_externe",
    ]
    assert [row.image for row in analysis.valid] == [media]


def test_unusable_file_is_explained(admin_client: Client) -> None:
    upload = make_upload("test.csv", b"a;b\n1;2")
    page = admin_client.post(UPLOAD_URL, {"file": upload}).text
    assert "Colonnes manquantes" in page
    assert not ImportJob.objects.exists()


def test_file_without_valid_row(admin_client: Client) -> None:
    url = send(admin_client, make_row(niveau="C2"))
    assert "Aucune ligne ne peut être importée" in admin_client.get(url).text


def test_old_previews_expire(admin_client: Client) -> None:
    url = send(admin_client, make_row())
    ImportJob.objects.update(created_at=timezone.now() - timedelta(hours=25))
    assert admin_client.get(url).status_code == 410
    erase_expired_previews()
    assert ImportJob.objects.get().content == ""
    assert admin_client.get(url).status_code == 410
    admin_client.post(f"{url}confirmer/")
    assert not Question.objects.exists()
    send(admin_client, make_row())
    assert ImportJob.objects.count() == 1


def test_template_can_be_filled_and_read(teacher_client: Client) -> None:
    response = teacher_client.get(f"{UPLOAD_URL}modele.csv")
    header, *examples = csv_file.decode(response.content).splitlines()
    assert header == ";".join(csv_file.COLUMNS)
    parsed = [
        parse_question(row.values) for row in csv_file.read_rows(csv_file.decode(response.content))
    ]
    assert [errors for _, errors in parsed] == [[]] * len(examples)
    assert {question.draft.kind for question, _ in parsed if question} == set(Kind)


def test_examples_of_the_template_are_not_imported(teacher_client: Client) -> None:
    template = teacher_client.get(f"{UPLOAD_URL}modele.csv").content
    upload = make_upload("modele.csv", template)
    page = teacher_client.post(UPLOAD_URL, {"file": upload}, follow=True).text
    assert "4 lignes d&#x27;exemple du modèle ignorées" in page.replace("'", "&#x27;")
    assert "seulement les exemples" in page

    # An example that the teacher rewrites becomes an ordinary question.
    changed = template.replace(b"Exemple : Nous ___ en classe.", b"Question test 1")
    upload = make_upload("modele.csv", changed)
    page = teacher_client.post(UPLOAD_URL, {"file": upload}, follow=True).text
    assert "<strong>1</strong> ligne valable" in page


def test_examples_fit_the_pictures_and_topics_of_the_site() -> None:
    names = {picture.name for picture in read_catalogue()}
    for example in EXAMPLES:
        assert Topic.objects.filter(name=example["theme"]).exists()
        if example["type"] == Kind.QCM_IMAGE:
            assert {example[f"choix_{n}"] for n in range(1, 5)} <= names


def test_every_column_is_explained() -> None:
    explained = [name for group in COLUMN_GROUPS for item in group.columns for name in item.columns]
    assert sorted(explained) == sorted(csv_file.COLUMNS)


def test_all_problems_of_a_row_are_shown_together(admin_user: User) -> None:
    row = make_row(niveau="C2", theme="Inconnu", source="Inconnue", image="absente")
    analysis = imports.analyse(csv_file.decode(make_csv(row)), admin_user)
    columns = [problem.column for problem in analysis.errors[0].reasons]
    assert columns == ["niveau", "theme", "source", "image"]


def test_the_closest_name_is_suggested(admin_user: User) -> None:
    analysis = imports.analyse(csv_file.decode(make_csv(make_row(theme="Artcles"))), admin_user)
    problem = analysis.errors[0].reasons[0]
    assert problem.fix.startswith("Voulez-vous dire « Articles » ?")


@pytest.mark.django_db(transaction=True)
def test_same_file_confirmed_twice_at_once(admin_user: User) -> None:
    create_references()
    data = make_csv(*(make_row(enonce=f"Question test {n}") for n in range(20)))
    jobs = [
        imports.start_import(file_name="test.csv", data=data, user=admin_user) for _ in range(2)
    ]
    confirmations = [
        partial(imports.confirm_import, job.pk, user=admin_user, publish=False) for job in jobs
    ]
    results = run_together([*confirmations])
    assert not any(isinstance(result, BusinessError) for result in results)
    assert Question.objects.count() == 20


def test_largest_file_uses_few_queries(admin_user: User) -> None:
    rows = [make_row(enonce=f"Question test {n}") for n in range(csv_file.MAX_ROWS)]
    job = imports.start_import(file_name="test.csv", data=make_csv(*rows), user=admin_user)
    before = len(connection.queries_log)
    imports.confirm_import(job.pk, user=admin_user, publish=True)
    assert Question.objects.count() == csv_file.MAX_ROWS
    assert len(connection.queries_log) - before < 100
