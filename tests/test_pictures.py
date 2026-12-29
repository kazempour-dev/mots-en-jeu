"""The pictures of the site and the questions whose choices are pictures."""

import json
import re
from pathlib import Path

import pytest
from django.conf import settings as site
from django.core.management import call_command
from django.test import Client
from pytest_django import Settings

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.games.domain.states import Action
from apps.games.selectors import personal_state, public_state
from apps.questions.domain import csv_file
from apps.questions.domain.csv_question import ParsedQuestion, parse_question
from apps.questions.domain.drafts import Kind, validate_draft
from apps.questions.models import MediaFile, Question, Status, Topic
from apps.questions.services.imports import analyse, confirm_import, start_import
from apps.questions.services.media import delete_media
from apps.questions.services.pictures import FOLDER, load_pictures, read_catalogue
from tests.factories import (
    add_file,
    add_player,
    make_csv,
    make_draft,
    make_game,
    make_image,
    make_question,
    make_row,
    picture_question,
)
from tests.test_game_services import answer, command, refusal

SAMPLE = site.BASE_DIR / "content" / "sample-questions.csv"
# The complete set is not in the public repository.
COMPLETE_SET = [
    *site.BASE_DIR.glob("questions_francais_A1_B1.csv"),
    *sorted((site.BASE_DIR / "content" / "questions").glob("*.csv")),
]


@pytest.fixture(autouse=True)
def _media_folder(settings: Settings, tmp_path: Path) -> None:
    settings.MEDIA_ROOT = tmp_path


def read_questions(files: list[Path]) -> list[ParsedQuestion]:
    questions = []
    for path in files:
        for row in csv_file.read_rows(csv_file.decode(path.read_bytes())):
            parsed, errors = parse_question(row.values)
            assert parsed and not errors and not row.errors, (path.name, row.number, errors)
            questions.append(parsed)
    return questions


# The files of the project


def test_drawings_are_harmless() -> None:
    files = {picture.file for picture in read_catalogue()}
    assert {path.name for path in FOLDER.iterdir()} - {"pictures.csv"} == files
    for name in files:
        if not name.endswith(".svg"):
            continue
        drawing = (FOLDER / name).read_text()
        assert drawing.lstrip().startswith("<svg")
        assert not re.search(r"<(script|style|image|foreignObject|a|use)\b", drawing)
        assert not re.search(r"\bon\w+=|href|url\((?!#)|javascript:", drawing)


def test_photos_are_light_free_and_credited() -> None:
    for picture in read_catalogue():
        assert picture.author, picture.name
        assert picture.licence, picture.name
        if picture.path.suffix == ".webp":
            assert picture.path.stat().st_size <= 60_000, picture.name
            assert picture.licence in ("CC0", "Domaine public"), picture.name
            assert picture.source_url.startswith("https://"), picture.name
        else:
            assert picture.path.suffix == ".svg"


def test_descriptions_do_not_say_the_name() -> None:
    catalogue = read_catalogue()
    assert len({picture.name.lower() for picture in catalogue}) == len(catalogue)
    # Two pictures with the same description could not be told apart.
    assert len({picture.description for picture in catalogue}) == len(catalogue)
    for picture in catalogue:
        assert picture.description
        name = picture.name.rpartition(" : ")[2]
        assert not re.search(rf"\b{re.escape(name)}\b", picture.description, re.IGNORECASE)


@pytest.mark.parametrize("files", [[SAMPLE], COMPLETE_SET], ids=["sample", "complete"])
def test_question_files_are_valid(files: list[Path]) -> None:
    questions = read_questions(files)
    names = {picture.name for picture in read_catalogue()}
    topics = {picture.topic for picture in read_catalogue()}
    for question in questions:
        assert not question.image or question.image in names
        # A question without its own image falls back on its topic: it always shows a visual.
        assert question.topic in topics
        if question.draft.kind is Kind.QCM_IMAGE:
            assert set(question.draft.choices) <= names
    fingerprints = [question.draft.fingerprint for question in questions]
    assert len(set(fingerprints)) == len(questions)
    assert len({question.external_id for question in questions}) == len(questions)


def test_sample_has_one_question_for_each_topic() -> None:
    questions = read_questions([SAMPLE])
    illustrated = {picture.topic for picture in read_catalogue() if picture.topic}
    topics = [question.topic for question in questions]
    assert len(set(topics)) == len(topics)
    assert set(topics) <= illustrated
    assert len(questions) == 30
    assert {question.licence for question in questions} == {"CC BY-SA 4.0"}


# The media library


@pytest.mark.django_db
def test_pictures_are_loaded_once(teacher: User) -> None:
    first, second = read_catalogue()[:2]
    # A teacher has a private file with the same name: both stay.
    add_file(teacher, "image", make_image(), name=first.name)
    call_command("load_pictures")
    assert MediaFile.objects.filter(is_shared=True).count() == len(read_catalogue())
    MediaFile.objects.filter(name=second.name).update(alternative_text="Ancien texte")
    assert load_pictures() == 0

    picture = MediaFile.objects.get(name=second.name)
    assert picture.alternative_text == second.description
    assert re.fullmatch(r"[0-9a-f]{32}\.svg", picture.file.name)
    assert picture.author == "OpenMoji"
    assert MediaFile.objects.get(uploaded_by=teacher).alternative_text == "Image test"


@pytest.mark.django_db
def test_a_question_without_image_shows_its_topic(teacher: User, admin_user: User) -> None:
    load_pictures()
    topic = Topic.objects.get(name="Négation")
    question = make_question(teacher)
    Question.objects.update(topic=topic)
    question = Question.objects.get()
    assert question.visual == topic.image
    chosen = add_file(teacher, "image", make_image())
    question.image = chosen
    assert question.visual == chosen
    with pytest.raises(BusinessError, match="un thème"):
        delete_media(MediaFile.objects.get(name="thème : Négation"), user=admin_user)
    # A choice made by a person is kept.
    Topic.objects.filter(pk=topic.pk).update(image=chosen)
    load_pictures()
    assert Topic.objects.get(pk=topic.pk).image == chosen


@pytest.mark.django_db
def test_library_can_be_searched(teacher_client: Client, teacher: User) -> None:
    add_file(teacher, "image", make_image(), name="Photo.png")
    assert "Photo.png" in teacher_client.get("/questions/medias/?nom=photo").text
    assert "Aucun fichier ne porte ce nom" in teacher_client.get("/questions/medias/?nom=xyz").text


# The question bank


def test_four_different_pictures_are_needed() -> None:
    def problems(*names: str) -> list[str]:
        draft = make_draft(kind=Kind.QCM_IMAGE, choices=names, correct_choice=1)
        return [error.message for error in validate_draft(draft)]

    assert problems("a", "b", "c", "d") == []
    assert problems("a", "b", "c") == ["Il faut 4 images."]
    assert problems("a", "b", "c", "a") == ["Deux choix sont identiques."]


@pytest.mark.django_db
def test_import_finds_the_pictures(admin_user: User) -> None:
    names = [picture.name for picture in picture_question(admin_user)["pictures"]]
    choices = {f"choix_{n}": name.upper() for n, name in enumerate(names, start=1)}
    row = make_row(type="qcm_image", **choices)
    unknown = make_row(type="qcm_image", enonce="Autre", **(choices | {"choix_3": "absente"}))
    missing = make_row(type="qcm_image", enonce="Encore", **(choices | {"choix_4": ""}))
    content = make_csv(row, unknown, missing)
    reasons = [
        [reason.description for reason in item.reasons]
        for item in analyse(csv_file.decode(content), admin_user).rejected
    ]
    assert reasons == [
        ["image : « absente » n'est pas dans la médiathèque."],
        ["choix : Il faut 4 images."],
    ]
    job = start_import(file_name="a.csv", data=content, user=admin_user)
    confirm_import(job.pk, user=admin_user, publish=True)
    question = Question.objects.get()
    assert [picture.name for picture in question.pictures] == names
    assert question.to_draft().readable_solution == "Secret 2"


@pytest.mark.django_db
def test_teacher_creates_and_edits_a_picture_question(
    teacher_client: Client, teacher: User
) -> None:
    pictures = picture_question(teacher)["pictures"]
    data = {
        "level": "A1",
        "topic": "1",
        "statement": "Question test 1",
        "time_limit": "20",
        "source": "1",
        "correct_choice": "3",
    } | {f"picture_{n}": str(picture.pk) for n, picture in enumerate(pictures, start=1)}
    ids = make_question(teacher, private=True)
    data |= {"topic": str(ids.topic_id), "source": str(ids.source_id)}
    url = "/questions/nouvelle/qcm_image/"
    assert "Il faut 4 images." in teacher_client.post(url, data | {"picture_4": ""}).text
    preview = teacher_client.post(url, data | {"preview": ""}).text
    assert pictures[0].file.url in preview

    page = teacher_client.post(url, data | {"save": ""}, follow=True).text
    assert all(picture.file.url in page for picture in pictures)
    question = Question.objects.get(type=Kind.QCM_IMAGE)
    edit = teacher_client.get(f"/questions/{question.pk}/modifier/").text
    assert f'<option value="{pictures[3].pk}" selected' in edit
    with pytest.raises(BusinessError, match="utilisé par une question"):
        delete_media(pictures[0], user=teacher)


# The live game and practice


@pytest.mark.django_db
def test_names_of_pictures_stay_secret_until_closing(teacher: User) -> None:
    game = make_game(teacher, picture_question(teacher))
    alice, _ = add_player(game, "Alice")
    bob, _ = add_player(game, "Bob")
    command(game, Action.START)
    state = public_state(game.pk)
    shown = state["question"]["choices"]
    assert [set(choice) for choice in shown] == [{"address", "text"}] * 4
    assert "secret" not in json.dumps([state, personal_state(alice.pk, game.state, 1)]).lower()

    assert refusal(lambda: answer(alice, 5)) == "invalid_message"
    assert refusal(lambda: answer(alice, "Secret 2")) == "invalid_message"
    answer(alice, 2, after=0)
    answer(bob, 3)
    command(game, Action.CLOSE)
    state = public_state(game.pk)
    assert state["solution"]["text"] == "Secret 2"
    assert state["solution"]["correct_choice"] == 2
    assert state["solution"]["distribution"] == [0, 1, 1, 0]
    assert state["question"]["choices"] == shown


@pytest.mark.django_db
def test_game_keeps_its_pictures(teacher: User) -> None:
    game = make_game(teacher, picture_question(teacher))
    assert game.quiz
    picture = MediaFile.objects.get(name="Secret 1.png")
    game.quiz.delete()
    Question.objects.all().delete()
    with pytest.raises(BusinessError, match="servi dans une partie"):
        delete_media(picture, user=teacher)


@pytest.mark.django_db
def test_practice_with_pictures(client: Client, teacher: User) -> None:
    make_question(teacher, status=Status.PUBLISHED, **picture_question(teacher))
    client.post("/entrainement/", {"niveau": "A1", "topic": "", "count": "5"})
    page = client.get("/entrainement/question/").text
    assert page.count("answer__picture") == 4
    assert "Secret" not in page
    page = client.post("/entrainement/question/", {"number": "1", "answer": "2"}, follow=True).text
    assert "Juste" in page
    assert "Secret 2" in page


@pytest.mark.django_db
def test_images_are_credited(client: Client) -> None:
    load_pictures()
    page = client.get("/sources-et-licences/").text
    assert "openmoji.org" in page
    assert "CC BY-SA 4.0" in page
    # Compositions of drawings are not listed among the photos.
    assert "composition faite pour ce site" not in page
    photo = MediaFile.objects.get(name="photo : plage")
    assert photo.author in page
    assert photo.source_url in page


@pytest.mark.django_db
def test_sample_is_credited_with_its_own_licence(client: Client, admin_user: User) -> None:
    load_pictures()
    job = start_import(file_name="a.csv", data=SAMPLE.read_bytes(), user=admin_user)
    confirm_import(job.pk, user=admin_user, publish=True)
    page = client.get("/sources-et-licences/").text
    assert "30 questions publiées." in page
    assert "Licence\u00a0: CC BY-SA 4.0." in page
    assert "Contenu original du site" not in page
