"""The first steps, the test of a quiz, the form of one question and the help pages."""

from typing import Any

import pytest
from django.db import IntegrityError
from django.test import Client
from django.urls import reverse
from pytest_django import Settings

from apps.accounts.first_steps import find_first_steps
from apps.accounts.models import User
from apps.classrooms.models import Classroom
from apps.games.domain.states import Action, State
from apps.games.models import Game
from apps.games.services import hosting, playing
from apps.questions.domain.drafts import Kind
from apps.questions.forms import TEACHER_ATTRIBUTION
from apps.questions.models import Question, Source, Status, Topic
from apps.quizzes.models import Quiz
from apps.reports.selectors import build_report, finished_games
from tests.factories import add_player, make_game, make_question, make_quiz

pytestmark = pytest.mark.django_db


@pytest.fixture
def quiz(teacher: User) -> Quiz:
    return make_quiz(teacher, make_question(teacher, status=Status.PUBLISHED))


def start_test(client: Client, quiz: Quiz) -> Game:
    response = client.post(reverse("games:try", args=[quiz.pk]))
    game = Game.objects.latest("created_at")
    assert response.headers["Location"] == reverse("games:test", args=[game.public_id])
    return game


def begin(game: Game) -> None:
    hosting.run_command(game.pk, Action.START, seen_version=game.state_version)


def test_teacher_sees_both_screens(teacher_client: Client, quiz: Quiz) -> None:
    game = start_test(teacher_client, quiz)
    assert game.is_test
    page = teacher_client.get(reverse("games:test", args=[game.public_id])).text
    for name in ("games:host", "games:play"):
        url = reverse(name, args=[game.public_id])
        assert f'src="{url}"' in page
        screen = teacher_client.get(url)
        assert screen.status_code == 200
        assert screen.headers["X-Frame-Options"] == "SAMEORIGIN"
        assert "frame-ancestors 'self'" in screen.headers["Content-Security-Policy"]
        assert "default-src 'self'" in screen.headers["Content-Security-Policy"]


def test_real_games_cannot_be_framed(teacher_client: Client, teacher: User) -> None:
    game = make_game(teacher)
    screen = teacher_client.get(reverse("games:host", args=[game.public_id]))
    assert screen.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in screen.headers["Content-Security-Policy"]


def test_students_cannot_enter_a_test(teacher_client: Client, client: Client, quiz: Quiz) -> None:
    game = start_test(teacher_client, quiz)
    page = client.post("/rejoindre/", {"pin": game.pin}).text
    assert "Aucune partie n&#x27;a ce code" in page


def test_test_games_stay_out_of_lists_and_reports(
    teacher_client: Client, teacher: User, quiz: Quiz
) -> None:
    game = start_test(teacher_client, quiz)
    begin(game)
    assert "Quiz test" not in teacher_client.get("/parties/").text
    hosting.end_test_games(teacher)
    game.refresh_from_db()
    assert game.state == State.FINISHED
    assert "Quiz test" not in teacher_client.get("/parties/").text
    assert not finished_games(teacher).exists()
    for name in ("game", "game_questions", "game_players"):
        assert (
            teacher_client.get(reverse(f"reports:{name}", args=[game.public_id])).status_code == 404
        )


def test_test_game_never_belongs_to_a_class(teacher: User, quiz: Quiz) -> None:
    game, _ = playing.start_test_game(quiz, teacher=teacher)
    classroom = Classroom.objects.create(name="Classe test", start_year=2026, teacher=teacher)
    with pytest.raises(IntegrityError):
        hosting.link_classroom(game, classroom)


def test_a_new_test_ends_the_previous_one(teacher_client: Client, quiz: Quiz) -> None:
    first = start_test(teacher_client, quiz)
    second = start_test(teacher_client, quiz)
    first.refresh_from_db()
    assert (first.state, second.state) == (State.FINISHED, State.LOBBY)
    response = teacher_client.get(reverse("games:test", args=[first.public_id]), follow=True)
    assert "Cet essai est terminé." in response.text


def test_only_the_owner_tests_a_quiz(quiz: Quiz) -> None:
    other = Client()
    other.force_login(User.objects.create_user("autre@example.test", "Autre Prof"))
    assert other.post(reverse("games:try", args=[quiz.pk])).status_code == 404


def test_empty_quiz_cannot_be_tested(teacher_client: Client, teacher: User) -> None:
    empty = make_quiz(teacher)
    response = teacher_client.post(reverse("games:try", args=[empty.pk]), follow=True)
    assert "aucune question publiée" in response.text
    assert not Game.objects.exists()


def test_first_steps_follow_the_teacher(teacher_client: Client, teacher: User) -> None:
    def next_step() -> str | None:
        steps = find_first_steps(teacher)
        page = teacher_client.get("/espace/").text
        assert ("Vos premiers pas" in page) == (steps is not None)
        return steps.next if steps else None

    assert next_step() == "classroom"
    Classroom.objects.create(name="Classe test", start_year=2026, teacher=teacher)
    empty = make_quiz(teacher)
    assert next_step() == "quiz"
    question = make_question(teacher, status=Status.PUBLISHED)
    empty.items.create(question=question, position=1)
    assert next_step() == "test"
    test, _ = playing.start_test_game(empty, teacher=teacher)
    assert next_step() == "test"
    begin(test)
    assert next_step() == "play"
    game = hosting.create_game(empty, teacher=teacher)
    assert next_step() == "play"
    add_player(game, "Alice")
    begin(game)
    assert next_step() is None


def test_question_of_a_teacher_needs_few_fields(teacher_client: Client) -> None:
    page = teacher_client.get("/questions/nouvelle/qcm/").text
    source = Source.objects.get()
    assert f'<option value="{source.pk}" selected>' in page
    data = {
        "level": "A1",
        "topic": Topic.objects.get(name="Articles").pk,
        "statement": "Question test 1",
        "choice_1": "Choix A",
        "choice_2": "Choix B",
        "correct_choice": "1",
        "time_limit": "20",
        "source": source.pk,
    }
    teacher_client.post("/questions/nouvelle/qcm/", data | {"publish": ""})
    question = Question.objects.get()
    assert question.status == Status.PUBLISHED
    assert question.attribution == TEACHER_ATTRIBUTION


def test_an_error_in_the_folded_options_is_visible(teacher_client: Client) -> None:
    page = teacher_client.post("/questions/nouvelle/qcm/", {"time_limit": "500"}).text
    folded = page.partition("<summary>Plus d'options")[0].rpartition("<details")[2]
    assert "open" in folded


def test_guide_shows_the_address_of_the_site(teacher_client: Client, settings: Settings) -> None:
    settings.PUBLIC_BASE_URL = "https://site.example.test"
    assert "<strong>site.example.test</strong>" in teacher_client.get("/aide/guide/").text


def test_order_question_starts_with_its_instruction(teacher_client: Client) -> None:
    page = teacher_client.get("/questions/nouvelle/ordre/").text
    assert "Remets les mots dans le bon ordre.</textarea>" in page


def test_questions_with_the_same_statement_can_be_told_apart(
    teacher_client: Client, teacher: User
) -> None:
    order: dict[str, Any] = {
        "kind": Kind.ORDRE,
        "statement": "Remets les mots dans le bon ordre.",
        "choices": (),
        "correct_choice": None,
        "answers": ("Je", "suis", "ici."),
        "status": Status.PUBLISHED,
    }
    question = make_question(teacher, **order)
    quiz = make_quiz(teacher)
    page = teacher_client.get(f"/quiz/{quiz.pk}/ajouter/").text
    assert "mots\N{NO-BREAK SPACE}: ici. / Je / suis" in page
    assert "Je suis ici." not in page
    assert "Je suis ici." in teacher_client.get(f"/questions/{question.pk}/").text

    quiz.items.create(question=question, position=1)
    game = hosting.create_game(quiz, teacher=teacher)
    add_player(game, "Alice")
    begin(game)
    game.refresh_from_db()
    hosting.run_command(game.pk, Action.CLOSE, seen_version=game.state_version)
    label = build_report(Game.objects.all()).questions[0].label
    assert label == "Remets les mots dans le bon ordre\u00a0: Je suis ici."
