"""Any whole number of questions: one rule for practice, automatic quizzes and games."""

from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.test import Client

from apps.accounts.models import User
from apps.core.models import SiteSettings
from apps.core.question_count import CountChoice, CountLimits
from apps.core.selectors import get_site_settings
from apps.games.models import Game
from apps.practice.views import SESSION_KEY
from apps.questions.models import Status
from apps.quizzes.models import Quiz
from tests.factories import create_references, make_question, make_quiz

pytestmark = pytest.mark.django_db
PRACTICE = "/entrainement/"
WRONG = ["", "0", "-3", "2.5", "2,5", "cinq", "101", "9" * 40, "1e1"]
REFUSED = "Le nombre de questions doit être un nombre entier"


@pytest.fixture(autouse=True)
def bank(teacher: User) -> None:
    create_references()
    for _ in range(7):
        make_question(teacher, status=Status.PUBLISHED)


@pytest.fixture
def quiz(teacher: User) -> Quiz:
    questions = [make_question(teacher, status=Status.PUBLISHED) for _ in range(6)]
    return make_quiz(teacher, *questions)


def practise(client: Client, count: Any) -> str:
    return client.post(PRACTICE, {"niveau": "A1", "topic": "", "count": count}, follow=True).text


def test_the_rule() -> None:
    limits = CountLimits(3, 100)
    assert limits.fit(34) == CountLimits(3, 34)
    # A small quiz still plays.
    assert limits.fit(2) == CountLimits(2, 2)
    assert limits.refuses(2, 34) and not limits.refuses(2, 2)
    assert (limits.lower(50, 34), limits.lower(500, 340)) == (34, 100)
    choice = CountChoice("count", "10", limits, available=4, seconds=60)
    assert (choice.shown, choice.minutes) == ("4", 4)
    assert CountChoice("count", "x", limits, 4, 60, error="Erreur").shown == "x"


@pytest.mark.parametrize("count", WRONG)
def test_practice_refuses_other_numbers(client: Client, count: str) -> None:
    page = practise(client, count)
    assert REFUSED in page.replace("\u00a0", " ")
    assert SESSION_KEY not in client.session


@pytest.mark.parametrize(("count", "drawn"), [(1, 1), (4, 4), (7, 7), (30, 7)])
def test_practice_accepts_any_whole_number(client: Client, count: int, drawn: int) -> None:
    page = practise(client, count)
    questions = client.session[SESSION_KEY]["questions"]
    assert len(set(questions)) == len(questions) == drawn
    assert ("Nombre réduit à 7" in page) == (count > drawn)


def test_finish_now(client: Client) -> None:
    practise(client, 5)
    assert "Terminer maintenant" not in client.get("/entrainement/question/").text
    # Nothing answered yet: the question comes back.
    assert client.post("/entrainement/terminer/").headers["Location"] == "/entrainement/question/"
    client.post("/entrainement/question/", {"answer": "2", "number": 1})
    assert "Terminer maintenant" in client.get("/entrainement/question/").text
    page = client.post("/entrainement/terminer/", follow=True).text
    assert "Bilan de ton entraînement" in page
    assert len(client.session[SESSION_KEY]["questions"]) == 1
    client.session.flush()
    assert Client().post("/entrainement/terminer/").headers["Location"] == PRACTICE


@pytest.mark.parametrize("count", [*WRONG, "2"])
def test_a_quiz_and_a_game_refuse_other_numbers(
    teacher_client: Client, quiz: Quiz, count: str
) -> None:
    page = teacher_client.post("/quiz/nouveau/", {"levels": "A1", "count": count})
    assert REFUSED in page.text.replace("\u00a0", " ")
    data = {"mode": "classique", "question_count": count}
    page = teacher_client.post(f"/quiz/{quiz.pk}/lancer/", data)
    assert REFUSED in page.text.replace("\u00a0", " ")
    assert not Game.objects.exists()


@pytest.mark.parametrize(
    ("data", "played"),
    [
        ({"question_count": "4"}, 4),
        ({"question_count": "50"}, 6),
        ({"question_count": "", "whole_quiz": "on"}, 6),
    ],
)
def test_a_game_plays_the_chosen_number(
    teacher_client: Client, quiz: Quiz, data: dict[str, str], played: int
) -> None:
    teacher_client.post(f"/quiz/{quiz.pk}/lancer/", {"mode": "classique", **data})
    assert Game.objects.get().questions.count() == played


def test_a_saved_quiz_of_two_questions_still_plays(teacher: User, teacher_client: Client) -> None:
    small = make_quiz(teacher, *(make_question(teacher, status=Status.PUBLISHED) for _ in range(2)))
    address = f"/quiz/{small.pk}/lancer/"
    assert 'value="2" min="2" max="2"' in teacher_client.get(address).text
    teacher_client.post(address, {"mode": "classique", "question_count": "2"})
    assert Game.objects.get().questions.count() == 2


def test_the_page_says_what_is_available(client: Client) -> None:
    page = client.get(PRACTICE, {"niveau": "A1"}).text
    assert "7 questions disponibles" in page.replace("\u00a0", " ")
    assert 'value="7" min="1" max="7"' in page


def test_the_owner_changes_the_limits(client: Client) -> None:
    site = get_site_settings()
    site.practice_min_questions, site.practice_max_questions = 2, 5
    site.save()
    assert "entre 2 et 5" in practise(client, 6)
    assert "entre 2 et 5" in practise(client, 1)
    practise(client, 5)
    assert len(client.session[SESSION_KEY]["questions"]) == 5
    with pytest.raises(IntegrityError), transaction.atomic():
        SiteSettings.objects.update(practice_min_questions=6)
