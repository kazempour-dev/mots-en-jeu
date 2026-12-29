"""A game that goes on by itself: the clock of the server moves it."""

from datetime import timedelta

import pytest
from django.db import IntegrityError
from django.http import QueryDict
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.games import clock, presence
from apps.games.domain.modes import Mode
from apps.games.domain.pace import RANKING, SAVED, SUSPENSE, time_on_screen
from apps.games.domain.states import Action, State
from apps.games.forms import LaunchForm
from apps.games.models import Game
from apps.games.selectors import host_info
from apps.games.services import hosting
from tests.factories import add_player, create_references, make_game
from tests.test_game_services import answer, command

READING = 6


@pytest.fixture(autouse=True)
def references(db: None) -> None:
    create_references()


def make_automatic(teacher: User, count: int = 2) -> Game:
    game = make_game(teacher, *[{}] * count)
    Game.objects.filter(pk=game.pk).update(auto_seconds=READING)
    game.refresh_from_db()
    return game


def wait(game: Game) -> None:
    """Let the time of this screen pass, then the clock looks once."""
    Game.objects.filter(pk=game.pk, next_at__isnull=False).update(next_at=timezone.now())
    clock.move_games_on()
    game.refresh_from_db()


def time_left(game: Game) -> timedelta:
    game.refresh_from_db()
    assert game.next_at
    return game.next_at - game.last_activity_at


def test_time_of_each_screen() -> None:
    assert time_on_screen(State.QUESTION_CLOSED, 6) == SUSPENSE + timedelta(seconds=6)
    assert time_on_screen(State.QUESTION_CLOSED, 6, shows_answers=False) == SAVED
    assert time_on_screen(State.LEADERBOARD, 6) == RANKING
    for state in (State.LOBBY, State.QUESTION_OPEN, State.FINISHED):
        assert time_on_screen(state, 6) is None
    for state in State:
        assert time_on_screen(state, 0) is None


def test_the_game_goes_on_to_the_podium(teacher: User) -> None:
    game = make_automatic(teacher)
    alice, _ = add_player(game, "Alice")
    bob, _ = add_player(game, "Bob")
    command(game, Action.START)

    # Everybody answered: closed at once, and the answer is still shown.
    answer(alice, 2)
    clock.close_completed_questions()
    clock.move_games_on()
    game.refresh_from_db()
    assert game.state == State.QUESTION_OPEN
    answer(bob, 1)
    clock.close_completed_questions()
    clock.move_games_on()
    game.refresh_from_db()
    assert game.state == State.QUESTION_CLOSED
    assert time_left(game) == SUSPENSE + timedelta(seconds=READING)
    wait(game)
    assert game.state == State.LEADERBOARD
    assert time_left(game) == RANKING
    wait(game)
    assert (game.state, game.current_position, game.next_at) == (State.QUESTION_OPEN, 2, None)

    # Bob does not answer: the time ends, the answer is shown, then the end comes by itself.
    answer(alice, 2, position=2)
    clock.close_completed_questions()
    game.refresh_from_db()
    assert game.state == State.QUESTION_OPEN
    game.questions.filter(position=2).update(deadline=timezone.now() - timedelta(seconds=1))
    clock.close_due_questions()
    assert game.questions.get(position=2).close_reason == "deadline"
    wait(game)
    assert game.state == State.LEADERBOARD
    wait(game)
    assert (game.state, game.next_at) == (State.FINISHED, None)


def test_the_usual_game_waits_for_the_teacher(teacher: User) -> None:
    game = make_game(teacher)
    alice, _ = add_player(game, "Alice")
    command(game, Action.START)
    answer(alice, 2)
    clock.close_completed_questions()
    hosting.set_paused(game.pk, paused=True)
    clock.move_games_on()
    game.refresh_from_db()
    assert (game.state, game.next_at, game.is_paused) == (State.QUESTION_CLOSED, None, False)


def test_pause(teacher: User) -> None:
    game = make_automatic(teacher, 3)
    add_player(game, "Alice")
    command(game, Action.START)
    # Asked during a question, for the explanation that follows.
    hosting.set_paused(game.pk, paused=True)
    command(game, Action.CLOSE)
    assert (host_info(game.pk)["is_paused"], host_info(game.pk)["next_at"]) == (True, None)
    wait(game)
    assert game.state == State.QUESTION_CLOSED
    hosting.set_paused(game.pk, paused=False)
    # Not at once, so that a second click does no harm.
    clock.move_games_on()
    game.refresh_from_db()
    assert game.state == State.QUESTION_CLOSED
    assert host_info(game.pk)["next_at"]
    wait(game)
    assert game.state == State.LEADERBOARD

    # Going on by hand ends a pause.
    hosting.set_paused(game.pk, paused=True)
    command(game, Action.NEXT)
    game.refresh_from_db()
    assert (game.state, game.is_paused) == (State.QUESTION_OPEN, False)
    hosting.set_paused(game.pk, paused=True)
    hosting.set_paused(game.pk, paused=False)
    game.refresh_from_db()
    assert game.next_at is None
    hosting.set_paused(game.pk, paused=True)
    command(game, Action.END)
    game.refresh_from_db()
    assert (game.state, game.is_paused) == (State.FINISHED, False)


def test_the_game_waits_while_nobody_is_connected(
    teacher: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    game = make_automatic(teacher)
    alice, _ = add_player(game, "Alice")
    command(game, Action.START)
    answer(alice, 2)
    clock.close_completed_questions()
    monkeypatch.setattr(presence, "GRACE_SECONDS", -1)
    presence.mark_disconnected(game.pk, alice.pk, "test")
    wait(game)
    assert game.state == State.QUESTION_CLOSED
    presence.mark_connected(game.pk, alice.pk, "test")
    wait(game)
    assert game.state == State.LEADERBOARD


def test_several_clocks_move_once(teacher: User) -> None:
    game = make_automatic(teacher)
    add_player(game, "Alice")
    command(game, Action.START)
    command(game, Action.CLOSE)
    now = timezone.now() + timedelta(seconds=60)
    assert hosting.move_on_if_due(game.pk, now=now)
    later = Game.objects.get(pk=game.pk).next_at
    assert later
    assert not hosting.move_on_if_due(game.pk, now=later - timedelta(milliseconds=1))


def test_an_assessment_goes_on_without_answers(teacher: User) -> None:
    quiz = make_game(teacher, {}, {}).quiz
    assert quiz
    game = hosting.create_game(quiz, teacher=teacher, mode=Mode.EVALUATION, auto_seconds=READING)
    add_player(game, "Alice")
    command(game, Action.START)
    command(game, Action.CLOSE)
    assert time_left(game) == SAVED
    wait(game)
    assert (game.state, game.current_position) == (State.QUESTION_OPEN, 2)


@pytest.mark.parametrize(
    "changes",
    [
        {"auto_seconds": 1},
        {"auto_seconds": 90},
        {"is_paused": True},
        {"next_at": timezone.now()},
        {"auto_seconds": 6, "next_at": timezone.now()},
    ],
)
def test_the_database_refuses_impossible_games(teacher: User, changes: dict[str, object]) -> None:
    game = make_game(teacher)
    with pytest.raises(IntegrityError):
        Game.objects.filter(pk=game.pk).update(**changes)


@pytest.mark.parametrize(
    ("sent", "seconds"),
    [
        ("", 0),
        ("&auto_seconds=10", 0),
        ("&is_automatic=on", 6),
        ("&auto_seconds=10&is_automatic=on", 10),
    ],
)
def test_launch_form(teacher: User, sent: str, seconds: int) -> None:
    form = LaunchForm(QueryDict(f"mode=classique{sent}"), teacher=teacher, available=5)
    assert form.is_valid()
    assert form.cleaned_data["auto_seconds"] == seconds


def test_launch_page_creates_an_automatic_game(teacher: User, teacher_client: Client) -> None:
    quiz = make_game(teacher).quiz
    assert quiz
    data = {"mode": "classique", "is_automatic": "on", "auto_seconds": "15"}
    teacher_client.post(f"/quiz/{quiz.pk}/lancer/", data)
    game = Game.objects.latest("pk")
    assert game.auto_seconds == 15
    assert "Pause" in teacher_client.get(f"/parties/{game.public_id}/").content.decode()
