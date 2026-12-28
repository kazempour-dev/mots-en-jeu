"""Version 2, part 4: tour, examples, poster, richer reports and review quizzes."""

from pathlib import Path

import pytest
from django.test import Client
from django.urls import reverse

from apps.accounts.first_steps import TOUR
from apps.accounts.models import User
from apps.classrooms.models import Classroom
from apps.games.domain.modes import Mode
from apps.games.domain.states import Action
from apps.games.models import Game
from apps.games.services import hosting
from apps.questions.domain.drafts import Kind
from apps.questions.domain.guidance import GUIDANCE
from apps.questions.models import Question, Status
from apps.quizzes.models import Quiz
from apps.reports.domain.rates import Rate, compare, to_teach_again
from apps.reports.selectors import build_report, compare_games, questions_to_review
from tests.factories import add_player, make_game, make_question
from tests.test_game_modes import play
from tests.test_game_services import TEXT, command

pytestmark = pytest.mark.django_db


def finish(game: Game) -> Game:
    command(game, Action.END)
    return game


@pytest.fixture
def game(teacher: User) -> Game:
    """Two players: the first question is easy, the second hard."""
    game = make_game(teacher, {}, TEXT)
    alice, bob = (add_player(game, name)[0] for name in ("Alice", "Bob"))
    play(game, {alice: 2, bob: 2}, {alice: "hiver", bob: " Hiver"})
    return finish(game)


# Tour


def test_tour_has_at_most_five_steps_with_pictures() -> None:
    assert len(TOUR) <= 5
    for step in TOUR:
        assert Path(f"static/img/aide/{step.picture}.webp").exists()


def test_tour_starts_once_and_can_be_restarted(teacher: User, teacher_client: Client) -> None:
    User.objects.update(tour_seen_at=None)
    dashboard = reverse("accounts:dashboard")
    assert "data-starts" in teacher_client.get(dashboard).text
    assert teacher_client.post(reverse("accounts:finish_tour")).status_code == 204
    assert "data-starts" not in teacher_client.get(dashboard).text
    assert "data-starts" in teacher_client.get(dashboard, {"visite": ""}).text


# Questions


def test_every_type_has_a_good_and_a_bad_example(teacher_client: Client) -> None:
    assert set(GUIDANCE) == set(Kind)
    page = teacher_client.get(reverse("questions:create", args=["texte"])).text
    assert GUIDANCE[Kind.TEXTE].bad.statement in page


# Poster


def test_poster_opens_the_entry_page_only(teacher_client: Client) -> None:
    page = teacher_client.get(reverse("games:poster")).text
    assert "/rejoindre/" in page
    image = teacher_client.get(reverse("games:poster_qr_code"))
    assert image["Content-Type"] == "image/svg+xml"


# Reports


def rate(label: str, percent: int, expected: int = 10) -> Rate:
    return Rate(label, percent, expected, expected)


def test_topics_to_teach_again() -> None:
    rates = [rate("A", 60), rate("B", 40), rate("C", 0, expected=1), rate("D", 10)]
    assert [item.label for item in to_teach_again(rates)] == ["D", "B"]


def test_only_common_topics_are_compared() -> None:
    changes = compare([rate("A", 40), rate("B", 80)], [rate("B", 60), rate("A", 70), rate("C", 5)])
    assert [(item.label, item.difference) for item in changes] == [("B", -20), ("A", 30)]


def test_common_mistakes(game: Game) -> None:
    report = build_report(Game.objects.filter(pk=game.pk))
    assert [item.wrong_answers for item in report.questions] == [(), (("hiver", 2),)]


def test_report_says_that_it_is_not_a_grade(game: Game, teacher_client: Client) -> None:
    page = teacher_client.get(reverse("reports:game", args=[game.public_id])).text
    assert "pas une note officielle" in page
    assert "Erreurs fréquentes" in page
    assert "« hiver » (2)" in page.replace("\u00a0", " ")


def test_report_of_an_assessment_has_no_ranking(teacher: User, teacher_client: Client) -> None:
    quiz = make_game(teacher).quiz
    assert quiz
    game = hosting.create_game(quiz, teacher=teacher, mode=Mode.EVALUATION)
    alice, _ = add_player(game, "Alice")
    play(game, {alice: 2})
    page = teacher_client.get(reverse("reports:game", args=[game.public_id])).text
    assert "Rang" not in page
    assert "Alice" in page


def test_compare_two_games(teacher: User, game: Game, teacher_client: Client) -> None:
    classroom = Classroom.objects.create(name="Classe test", start_year=2026, teacher=teacher)
    address = reverse("reports:classroom", args=[classroom.pk])
    Game.objects.filter(pk=game.pk).update(classroom=classroom)
    assert "Avant et après" not in teacher_client.get(address).text
    assert game.quiz
    later = hosting.create_game(game.quiz, teacher=teacher, classroom=classroom)
    alice, _ = add_player(later, "Alice")
    play(later, {alice: 2}, {alice: "été"})
    finish(later)
    comparison = compare_games(game, later)
    assert comparison
    assert (comparison.total.before.percent, comparison.total.difference) == (50, 50)
    assert "▲ + 50" in teacher_client.get(address).text
    same = teacher_client.get(address, {"avant": later.pk, "apres": later.pk}).text
    assert "Choisissez deux parties différentes." in same


def test_review_quiz(teacher: User, game: Game, teacher_client: Client) -> None:
    report = build_report(Game.objects.filter(pk=game.pk))
    hard = Question.objects.get(statement="Question 2")
    assert questions_to_review(report) == [hard.pk]
    similar = make_question(teacher, status=Status.PUBLISHED, statement="Même thème")
    make_question(teacher, status=Status.PUBLISHED, statement="Autre niveau")
    Question.objects.filter(statement="Autre niveau").update(level="B1")
    teacher_client.post(reverse("reports:review_game", args=[game.public_id]))
    quiz = Quiz.objects.latest("pk")
    assert quiz.title == "Révision – Quiz test"
    ids = list(quiz.items.order_by("position").values_list("question", flat=True))
    # Question 1 was mastered in this game, but it is about the same topic.
    assert ids[0] == hard.pk
    assert similar.pk in ids
    assert not quiz.items.filter(question__level="B1").exists()


def test_no_review_quiz_after_a_success(teacher: User, teacher_client: Client) -> None:
    game = make_game(teacher)
    alice, _ = add_player(game, "Alice")
    play(game, {alice: 2})
    finish(game)
    response = teacher_client.post(
        reverse("reports:review_game", args=[game.public_id]), follow=True
    )
    assert "Aucune question à revoir" in response.text
    assert Quiz.objects.count() == 1
