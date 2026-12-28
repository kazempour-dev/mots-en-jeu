"""Countdown, avatars, reactions, streaks and moves on the leaderboard."""

import asyncio
import json
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest
from asgiref.sync import sync_to_async
from django.utils import timezone
from pytest_django import Settings

from apps.accounts.models import User
from apps.games import clock
from apps.games.domain.fun import Avatar, Reaction, least_used, streak
from apps.games.domain.states import Action, InvalidTransition
from apps.games.models import Game, GameQuestion, Player
from apps.games.selectors import host_info, personal_state, public_state
from apps.games.services import hosting, playing
from apps.questions.domain.themes import THEME_COUNT, theme_of
from tests.factories import add_player, create_references, make_game
from tests.test_game_live import as_host, as_player, session_of
from tests.test_game_services import answer, command, refusal


def test_avatars_are_shared_out() -> None:
    assert len(Avatar) == 24
    assert len(least_used([])) == 24
    assert least_used([avatar for avatar in Avatar if avatar != "loup"]) == [Avatar.LOUP]


def test_every_drawing_exists() -> None:
    for name in Avatar:
        assert Path(f"static/img/avatars/{name}.svg").read_text().startswith("<svg")
    for reaction in Reaction:
        assert Path(f"static/img/reactions/{reaction}.svg").read_text().startswith("<svg")


@pytest.mark.parametrize(
    ("qualities", "expected"), [([], 0), ([1, 1, 0.5, 1], 2), ([0, 1], 0), ([1, 1, 1], 3)]
)
def test_streak(qualities: list[float], expected: int) -> None:
    assert streak(qualities) == expected


def test_a_topic_keeps_its_colours() -> None:
    assert theme_of("Passé composé") == theme_of("Passé composé")
    assert {theme_of(f"Thème {n}") for n in range(200)} == set(range(THEME_COUNT))


@pytest.fixture
def slow_start(settings: Settings) -> None:
    settings.GAME_COUNTDOWN_SECONDS = 3.0


@pytest.mark.django_db
def test_nothing_of_the_question_leaves_during_the_countdown(
    teacher: User, slow_start: None
) -> None:
    game = make_game(teacher, {"statement": "Énoncé secret", "choices": ("Un", "Deux")})
    player, _ = add_player(game, "Alice")
    command(game, Action.START)
    state = public_state(game.pk)
    assert state["question"] is None
    assert "secret" not in json.dumps(state, ensure_ascii=False)
    assert state["countdown"]["opens_at"] - state["server_time"] <= 3000
    # A guess, sent before the question is visible, does not count.
    assert refusal(lambda: answer(player, 2)) == "answer_too_early"
    with pytest.raises(InvalidTransition):
        command(game, Action.CLOSE)

    question = game.questions.get()
    assert question.opened_at and question.deadline
    # The countdown takes nothing from the answer time.
    assert question.deadline - question.opened_at == timedelta(seconds=question.time_limit)


@pytest.mark.django_db
def test_the_clock_announces_a_question_once(teacher: User, slow_start: None) -> None:
    game = make_game(teacher)
    add_player(game, "Alice")
    command(game, Action.START)
    question = game.questions.get()
    now = timezone.now()
    assert not hosting.announce_question(question.pk, now=now)
    GameQuestion.objects.update(opened_at=now)
    clock.announce_questions()
    question.refresh_from_db()
    assert question.announced_at
    assert not hosting.announce_question(question.pk, now=timezone.now())
    assert public_state(game.pk)["question"]["statement"] == "Question 1"


@pytest.mark.django_db
def test_leaderboard_shows_who_moved(teacher: User) -> None:
    game = make_game(teacher, {}, {})
    alice, _ = add_player(game, "Alice")
    bob, _ = add_player(game, "Bob")
    command(game, Action.START)
    answer(alice, 2, after=0)
    command(game, Action.CLOSE)
    command(game, Action.NEXT)
    command(game, Action.NEXT)
    answer(bob, 2, position=2, after=0)
    Player.objects.filter(pk=alice.pk).update(score=100)
    command(game, Action.CLOSE)
    command(game, Action.NEXT)
    rows = {row["nickname"]: row for row in public_state(game.pk)["leaderboard"]}
    assert (rows["Bob"]["previous_rank"], rows["Bob"]["rank"]) == (2, 1)
    assert (rows["Alice"]["previous_rank"], rows["Alice"]["rank"]) == (1, 2)
    assert rows["Bob"]["previous_score"] == 0
    assert rows["Bob"]["avatar"].endswith(".svg")


@pytest.mark.django_db
def test_streak_is_shown_but_gives_no_points(teacher: User) -> None:
    game = make_game(teacher, {}, {}, {})
    player, _ = add_player(game, "Alice")
    for position, value in enumerate((2, 2, 1), start=1):
        command(game, Action.START if position == 1 else Action.NEXT)
        answer(player, value, position=position, after=0)
        command(game, Action.CLOSE)
        result = personal_state(player.pk, game.state, position)["result"]
        assert result["streak"] == (position if value == 2 else 0)
        assert result["points"] == (1000 if value == 2 else 0)
        command(game, Action.NEXT)


@pytest.mark.django_db
def test_avatar_only_changes_in_the_lobby(teacher: User) -> None:
    game = make_game(teacher)
    player, _ = add_player(game, "Alice")
    playing.choose_avatar(player, Avatar.CACTUS)
    assert "cactus" in host_info(game.pk)["players"][0]["avatar"]
    command(game, Action.START)
    playing.choose_avatar(player, Avatar.LION)
    player.refresh_from_db()
    assert player.avatar == Avatar.CACTUS


@pytest.fixture
def lobby(teacher: User, transactional_db: None) -> tuple[Game, str, str]:
    create_references()
    game = make_game(teacher)
    return game, session_of(teacher), add_player(game, "Alice", connected=False)[1]


@pytest.mark.asyncio
async def test_reactions_reach_the_big_screen_only(lobby: tuple[Game, str, str]) -> None:
    game, session, token = lobby
    async with as_host(game, session) as host, as_player(game, token) as alice:
        await host.next("host")
        await alice.send("reaction.send", reaction="feu")
        # The second one comes too fast and is dropped without a word.
        await alice.send("reaction.send", reaction="rire")
        assert (await host.next("reaction"))["reaction"] == "feu"
        await asyncio.sleep(1.1)
        await alice.send("reaction.send", reaction="bravo")
        assert (await host.next("reaction"))["reaction"] == "bravo"
        await alice.send("reaction.send", reaction="<b>insulte</b>")
        await alice.next("error", code="invalid_message")
        assert "reaction" not in [message["type"] for message in alice.received]


@pytest.mark.asyncio
async def test_avatar_choice_is_confirmed(lobby: tuple[Game, str, str]) -> None:
    game, session, token = lobby
    async with as_host(game, session) as host, as_player(game, token) as alice:
        await host.next("host")
        await alice.next("state")
        await alice.send("avatar.choose", avatar="robot")
        assert (await alice.next("state"))["me"]["avatar"] == "robot"
        assert "robot" in (await host.next("host"))["players"][0]["avatar"]


@pytest.mark.asyncio
async def test_question_follows_the_countdown(
    lobby: tuple[Game, str, str], settings: Settings
) -> None:
    settings.GAME_COUNTDOWN_SECONDS = 0.4
    game, session, token = lobby
    announce: Callable[[], object] = clock.announce_questions
    async with as_host(game, session) as host, as_player(game, token) as alice:
        await host.send("game.start", state_version=(await host.next("state"))["version"])
        waiting = await alice.next("state", state="QUESTION_OPEN")
        assert waiting["question"] is None
        await asyncio.sleep(0.5)
        await sync_to_async(announce)()
        opened = await alice.next("state", state="QUESTION_OPEN")
        assert opened["version"] == waiting["version"]
        await alice.send("answer.submit", question=1, value=2)
        await alice.next("answer.accepted", question=1)
