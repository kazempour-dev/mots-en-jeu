"""The WebSocket connections of players and teachers."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from asgiref.sync import sync_to_async
from asgiref.testing import ApplicationCommunicator
from channels.layers import get_channel_layer
from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY
from django.test import Client

from apps.accounts.models import User
from apps.games import clock, presence
from apps.games.consumers import PLAYER_COOKIE, Close, HostConsumer
from apps.games.models import Game
from config.asgi import application
from tests.conftest import PASSWORD
from tests.factories import add_player, create_references, make_game

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.asyncio]
ORIGIN = b"http://testserver"


class Browser:
    """A connection that remembers every message, to look for leaks."""

    def __init__(self, path: str, cookie: str, origin: bytes = ORIGIN) -> None:
        scope = {
            "type": "websocket",
            "path": path,
            "query_string": b"",
            "headers": [
                (b"origin", origin),
                (b"host", b"testserver"),
                (b"cookie", cookie.encode()),
            ],
            "subprotocols": [],
        }
        self.application: Any = ApplicationCommunicator(application, scope)  # type: ignore[no-untyped-call]
        self.received: list[dict[str, Any]] = []

    async def connect(self) -> bool:
        await self.application.send_input({"type": "websocket.connect"})
        event = await self.application.receive_output(timeout=5)
        return bool(event["type"] == "websocket.accept")

    async def disconnect(self) -> None:
        await self.application.send_input({"type": "websocket.disconnect", "code": 1000})
        await self.application.wait(timeout=5)

    async def send_text(self, text: str) -> None:
        await self.application.send_input({"type": "websocket.receive", "text": text})

    async def send(self, kind: str, **data: Any) -> None:
        await self.send_text(json.dumps({"v": 1, "type": kind, "data": data}))

    async def next(self, kind: str, **expected: Any) -> dict[str, Any]:
        """Wait for a message of this type that contains the expected values."""
        while True:
            event = await self.application.receive_output(timeout=5)
            message = json.loads(event["text"])
            self.received.append(message)
            data: dict[str, Any] = message["data"]
            if message["type"] == kind and all(data.get(k) == v for k, v in expected.items()):
                return data

    async def closing_code(self) -> int:
        while True:
            event = await self.application.receive_output(timeout=5)
            if event["type"] == "websocket.close":
                return int(event["code"])


@asynccontextmanager
async def connect(path: str, cookie: str = "") -> AsyncIterator[Browser]:
    browser = Browser(path, cookie)
    assert await browser.connect()
    yield browser
    await browser.disconnect()


def as_player(game: Game, token: str) -> Any:
    return connect(f"/ws/jeu/{game.public_id}/", f"{PLAYER_COOKIE}={token}")


def as_host(game: Game, session: str) -> Any:
    return connect(f"/ws/pilotage/{game.public_id}/", f"{settings.SESSION_COOKIE_NAME}={session}")


def session_of(user: User) -> str:
    client = Client()
    client.force_login(user)
    assert BACKEND_SESSION_KEY in client.session
    return client.cookies[settings.SESSION_COOKIE_NAME].value


@pytest.fixture
def game(teacher: User) -> Game:
    create_references()
    return make_game(teacher, {"explanation": "Explication secrète"}, {})


@pytest.fixture
def session(teacher: User) -> str:
    return session_of(teacher)


@pytest.fixture
def tokens(game: Game) -> list[str]:
    return [add_player(game, name, connected=False)[1] for name in ("Alice", "Bob")]


async def test_question_from_start_to_ranking(game: Game, session: str, tokens: list[str]) -> None:
    async with (
        as_host(game, session) as host,
        as_player(game, tokens[0]) as alice,
        as_player(game, tokens[1]) as bob,
    ):
        lobby = await host.next("state", state="LOBBY")
        info = await host.next("host")
        assert [player["nickname"] for player in info["players"]] == ["Alice", "Bob"]
        for player in (alice, bob):
            await player.next("state", state="LOBBY")

        await host.send("game.start", state_version=lobby["version"])
        opened = await alice.next("state", state="QUESTION_OPEN")
        assert opened["me"]["is_playing"] is True
        await alice.send("answer.submit", question=1, value=2)
        await alice.next("answer.accepted", question=1)
        await host.next("host", answered_count=1, expected_count=2)
        before_closing = json.dumps(host.received + alice.received, ensure_ascii=False)
        for secret in ("Explication", "solution", "correct", "result"):
            assert secret not in before_closing

        await bob.next("state", state="QUESTION_OPEN")
        await bob.send("answer.submit", question=1, value=1)
        await bob.next("answer.accepted", question=1)
        # Everybody answered, so the clock closes the question without waiting.
        await sync_to_async(clock.close_completed_questions)()
        closed = await alice.next("state", state="QUESTION_CLOSED")
        assert closed["me"]["result"]["quality"] == 1
        assert closed["solution"]["explanation"] == "Explication secrète"
        assert (await bob.next("state", state="QUESTION_CLOSED"))["me"]["result"]["points"] == 0

        await alice.send("feedback.submit", question=1, understood=True)
        await host.next("host", understood_count=1)
        await host.send("game.next", state_version=closed["version"])
        ranking = await host.next("state", state="LEADERBOARD")
        assert [row["nickname"] for row in ranking["leaderboard"]] == ["Alice", "Bob"]


async def test_player_reconnects_during_a_question(
    game: Game, session: str, tokens: list[str]
) -> None:
    async with as_host(game, session) as host, as_player(game, tokens[1]):
        async with as_player(game, tokens[0]) as alice:
            version = (await host.next("state"))["version"]
            await host.send("game.start", state_version=version)
            await alice.next("state", state="QUESTION_OPEN")
            await alice.send("answer.submit", question=1, value=2)
            await alice.next("answer.accepted")
        async with as_player(game, tokens[0]) as alice:
            state = await alice.next("state")
            assert (state["state"], state["me"]["answer"]) == ("QUESTION_OPEN", 2)
            # A resent answer is confirmed again, a different one is refused.
            await alice.send("answer.submit", question=1, value=2)
            await alice.next("answer.accepted")
            await alice.send("answer.submit", question=1, value=1)
            await alice.next("error", code="already_answered")


async def test_teacher_reconnects(game: Game, session: str, tokens: list[str]) -> None:
    async with as_player(game, tokens[0]) as alice:
        async with as_host(game, session) as host:
            await host.send("game.start", state_version=(await host.next("state"))["version"])
            await host.next("state", state="QUESTION_OPEN")
        await alice.next("state", state="QUESTION_OPEN")
        async with as_host(game, session) as host:
            state = await host.next("state", state="QUESTION_OPEN")
            await host.send("question.close", state_version=state["version"])
            await alice.next("state", state="QUESTION_CLOSED")


async def test_host_controls(game: Game, session: str, tokens: list[str]) -> None:
    async with as_host(game, session) as host, as_player(game, tokens[0]) as alice:
        lobby = await host.next("host", player_count=2)
        await host.send("entry.lock", locked=True)
        await host.next("host", entry_locked=True)
        await host.send("game.next", state_version=1)
        await host.next("error", code="invalid_transition")
        await host.send("game.start", state_version=99)
        await host.next("error", code="stale_state")

        await host.send("player.remove", player=lobby["players"][0]["id"])
        await alice.next("removed")
        assert await alice.closing_code() == Close.REMOVED
        await host.next("host", player_count=1)


async def test_ping_keeps_the_player_present(game: Game, tokens: list[str]) -> None:
    async with as_player(game, tokens[0]) as alice:
        await alice.send("ping", client_time=123.5)
        pong = await alice.next("pong", client_time=123.5)
        assert pong["version"] == 1
        assert len(await sync_to_async(presence.present_players)(game.pk)) == 1


async def test_invalid_messages_close_the_connection(game: Game, tokens: list[str]) -> None:
    invalid = ["{", "[]", '{"v":2}', "x" * 5000]
    invalid += ['{"v":1,"type":"game.start","data":{"state_version":1}}']
    async with as_player(game, tokens[0]) as alice:
        for text in invalid:
            await alice.send_text(text)
            await alice.next("error", code="invalid_message")
        assert await alice.closing_code() == Close.BAD_MESSAGES


async def test_flooding_is_refused(game: Game, tokens: list[str]) -> None:
    async with as_player(game, tokens[0]) as alice:
        for _ in range(31):
            await alice.send("ping", client_time=1)
        await alice.next("error", code="rate_limited")


async def test_control_characters_in_an_answer(game: Game, session: str, tokens: list[str]) -> None:
    async with as_host(game, session) as host, as_player(game, tokens[0]) as alice:
        await host.send("game.start", state_version=(await host.next("state"))["version"])
        await alice.next("state", state="QUESTION_OPEN")
        await alice.send("answer.submit", question=1, value="\0")
        await alice.next("error", code="invalid_message")


async def test_strangers_are_refused(game: Game, tokens: list[str]) -> None:
    def other_teacher() -> str:
        return session_of(User.objects.create_user("autre@example.test", "Autre", PASSWORD))

    other_session = await sync_to_async(other_teacher)()
    for connection, code in (
        (as_player(game, "faux"), Close.NOT_AUTHENTICATED),
        (as_host(game, ""), Close.NOT_AUTHENTICATED),
        (as_host(game, other_session), Close.NOT_FOUND),
    ):
        async with connection as browser:
            assert await browser.closing_code() == code


async def test_deactivated_teacher_loses_control(game: Game, teacher: User, session: str) -> None:
    async with as_host(game, session) as host:
        await host.next("host")
        await User.objects.filter(pk=teacher.pk).aupdate(is_active=False)
        await host.send("game.start", state_version=1)
        assert await host.closing_code() == Close.NOT_FOUND


async def test_other_websites_are_refused(game: Game, tokens: list[str]) -> None:
    path = f"/ws/jeu/{game.public_id}/"
    browser = Browser(path, f"{PLAYER_COOKIE}={tokens[0]}", origin=b"https://pirate.test")
    assert not await browser.connect()


async def test_quiet_connection_stays_open(game: Game, tokens: list[str]) -> None:
    """Channels waits 5 seconds for a message, and so did the Redis client before giving up."""
    async with as_player(game, tokens[0]) as alice:
        await alice.next("state")
        await asyncio.sleep(6)
        await alice.send("ping", client_time=1)
        await alice.next("pong")


async def test_late_update_for_a_closed_page_is_silent(
    game: Game, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail(*args: Any) -> None:
        # What Uvicorn raises once the browser has left.
        raise OSError

    monkeypatch.setattr(HostConsumer, "send_message", fail)
    consumer = HostConsumer()
    consumer.game_id = game.pk
    consumer.pending_info = None
    await consumer.host_info({})
    assert consumer.pending_info
    await consumer.pending_info


async def test_a_whole_school_can_connect_at_once() -> None:
    """The Redis client allows only 100 connections by default, then refuses players."""
    layer = get_channel_layer()
    assert layer
    names = [await layer.new_channel() for _ in range(300)]
    await asyncio.gather(*(layer.group_add("test-crowd", name) for name in names))
    await asyncio.gather(*(layer.group_discard("test-crowd", name) for name in names))
