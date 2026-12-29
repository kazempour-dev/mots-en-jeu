import asyncio
import json
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from typing import Any, ClassVar

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.utils import timezone
from pydantic import TypeAdapter, ValidationError

from apps.accounts.models import User
from apps.core.permissions import Access
from apps.games import broadcast, presence, protocol, selectors
from apps.games.domain.states import Action, InvalidTransition
from apps.games.models import Game, Player
from apps.games.services import hosting, playing
from apps.games.services.hosting import StaleCommand
from apps.games.services.playing import AnswerRefused

# By default Channels runs all database work of all players in a single thread.
_threads = ThreadPoolExecutor(max_workers=8, thread_name_prefix="game-db")

MAX_MESSAGES = 30
MESSAGES_WINDOW = 10.0
MAX_INVALID_MESSAGES = 5
# Two hundred answers in a second become a few updates of the teacher's counter.
HOST_INFO_DELAY = 0.4

# One reaction a second from each player, and what a big screen can show from all of them.
REACTION_DELAY = 1.0
MAX_REACTIONS_PER_SECOND = 8

PLAYER_COOKIE = "player_session"
# In the session of a visitor: the public number of the game they created.
GUEST_GAME = "guest-game"


class Close:
    """Codes after which the browser must not reconnect."""

    BAD_MESSAGES = 4400
    NOT_AUTHENTICATED = 4401
    NOT_FOUND = 4404
    REMOVED = 4408


async def run_in_thread[**P, R](function: Callable[P, R], *args: P.args, **kwargs: P.kwargs) -> R:
    call = database_sync_to_async(function, thread_sensitive=False, executor=_threads)
    result: R = await call(*args, **kwargs)
    return result


class GameConsumer(AsyncWebsocketConsumer):
    """What the player's and the teacher's connections have in common."""

    messages: ClassVar[TypeAdapter[Any]]
    game_id: int

    async def connect(self) -> None:
        self.recent: deque[float] = deque()
        self.invalid_count = 0
        self.group: str | None = None
        # Accepted first: a browser cannot read the reason of a refused connection.
        await self.accept()
        self.group = await self.identify()
        if self.group is None:
            return
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.send_state()

    async def disconnect(self, code: int) -> None:
        if self.group:
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def identify(self) -> str | None:
        """Return the group to listen to, or close the connection."""
        raise NotImplementedError

    async def handle(self, message: Any, received_at: Any) -> None:
        raise NotImplementedError

    async def send_state(self, public: dict[str, Any] | None = None) -> None:
        raise NotImplementedError

    async def receive(self, text_data: str | None = None, bytes_data: bytes | None = None) -> None:
        # Measured before anything else, because speed gives points.
        received_at = timezone.now()
        if self.group is None:
            return
        if self._is_flooding():
            await self.send_error("rate_limited")
            return
        try:
            if text_data is None or len(text_data) > protocol.MAX_MESSAGE_LENGTH:
                raise ValueError
            message = self.messages.validate_json(text_data)
        except (ValidationError, ValueError):
            await self._refuse_invalid()
            return
        match message:
            case protocol.Ping():
                await self.pong(message.data.client_time)
            case protocol.StateRequest():
                await self.send_state()
            case _:
                await self.handle(message, received_at)

    async def pong(self, client_time: float) -> None:
        version = await run_in_thread(self.beat)
        await self.send_message(
            "pong",
            {
                "client_time": client_time,
                "server_time": selectors.to_milliseconds(timezone.now()),
                "version": version,
            },
        )

    def beat(self) -> int:
        """Return the version of the game, so that the browser notices a lost message."""
        version: int = Game.objects.values_list("state_version", flat=True).get(pk=self.game_id)
        return version

    async def send_message(self, kind: str, data: dict[str, Any]) -> None:
        await self.send(json.dumps({"v": 1, "type": kind, "data": data}, ensure_ascii=False))

    async def send_error(self, code: str) -> None:
        await self.send_message("error", {"code": code, "message": protocol.ERRORS[code]})

    async def _refuse_invalid(self) -> None:
        self.invalid_count += 1
        await self.send_error("invalid_message")
        if self.invalid_count >= MAX_INVALID_MESSAGES:
            await self.close(Close.BAD_MESSAGES)

    def _is_flooding(self) -> bool:
        now = time.monotonic()
        while self.recent and self.recent[0] < now - MESSAGES_WINDOW:
            self.recent.popleft()
        self.recent.append(now)
        return len(self.recent) > MAX_MESSAGES

    async def game_state(self, event: dict[str, Any]) -> None:
        """The state of the game changed."""
        await self.send_state(event["public"])


class PlayerConsumer(GameConsumer):
    # Players have no account: their cookie proves who they are.
    access = Access.PUBLIC
    messages = protocol.player_messages
    player: Player

    async def identify(self) -> str | None:
        token = self.scope["cookies"].get(PLAYER_COOKIE)
        player = await run_in_thread(self._enter, token)
        if player is None:
            await self.close(Close.NOT_AUTHENTICATED)
            return None
        self.player = player
        self.last_reaction = 0.0
        self.game_id = player.game_id
        return broadcast.players_group(player.game_id)

    async def disconnect(self, code: int) -> None:
        await super().disconnect(code)
        if self.group:
            await run_in_thread(
                presence.mark_disconnected, self.game_id, self.player.pk, self.channel_name
            )

    def beat(self) -> int:
        presence.mark_connected(self.game_id, self.player.pk, self.channel_name)
        return super().beat()

    async def handle(self, message: Any, received_at: Any) -> None:
        match message:
            case protocol.AnswerSubmit():
                await self._answer(message.data, received_at)
            case protocol.FeedbackSubmit():
                await run_in_thread(
                    playing.save_feedback,
                    self.player,
                    position=message.data.question,
                    understood=message.data.understood,
                )
            case protocol.ReactionSend():
                await self._react(message.data)

    async def send_state(self, public: dict[str, Any] | None = None) -> None:
        await self.send_message("state", await run_in_thread(self._whole_state, public))

    async def game_state(self, event: dict[str, Any]) -> None:
        personal = event["players"].get(str(self.player.pk))
        if personal is None:
            # This player joined while the message was prepared.
            await self.send_state(event["public"])
            return
        await self.send_message("state", event["public"] | {"me": personal})

    async def player_removed(self, event: dict[str, Any]) -> None:
        if event["player_id"] == self.player.pk:
            await self.send_message("removed", {})
            await self.close(Close.REMOVED)

    async def _react(self, data: protocol.ReactionData) -> None:
        now = time.monotonic()
        # Too fast is not an error worth a message: the emoji is simply not shown.
        if now - self.last_reaction >= REACTION_DELAY:
            self.last_reaction = now
            await run_in_thread(playing.send_reaction, self.player, data.reaction)

    async def _answer(self, data: protocol.AnswerData, received_at: Any) -> None:
        try:
            await run_in_thread(
                playing.submit_answer,
                self.player,
                position=data.question,
                value=data.value,
                received_at=received_at,
            )
        except AnswerRefused as refusal:
            await self.send_error(refusal.code)
            return
        # The clock closes the question when everyone has answered. A check after each answer
        # would read every player again: with 8 classes, it slowed down all the answers.
        await self.send_message("answer.accepted", {"question": data.question})

    def _enter(self, token: str | None) -> Player | None:
        player = selectors.find_player(token)
        if player is None or player.game.public_id != self.scope["url_route"]["kwargs"]["game_id"]:
            return None
        presence.mark_connected(player.game_id, player.pk, self.channel_name)
        return player

    def _whole_state(self, public: dict[str, Any] | None) -> dict[str, Any]:
        public = public or selectors.public_state(self.game_id)
        personal = selectors.personal_state(self.player.pk, public["state"], public["position"])
        return public | {"me": personal}


class HostConsumer(GameConsumer):
    access = Access.SIGNED_IN
    messages = protocol.host_messages

    async def connect(self) -> None:
        self.pending_info: asyncio.Task[None] | None = None
        self.shown_reactions: deque[float] = deque(maxlen=MAX_REACTIONS_PER_SECOND)
        await super().connect()

    async def identify(self) -> str | None:
        game = await run_in_thread(self._find_game)
        if game is None:
            await self.close(Close.NOT_FOUND)
            return None
        self.game_id = game.pk
        return broadcast.hosts_group(game.pk)

    async def disconnect(self, code: int) -> None:
        if self.pending_info:
            self.pending_info.cancel()
        await super().disconnect(code)

    async def handle(self, message: Any, received_at: Any) -> None:
        # The account may have been deactivated since the connection.
        if await run_in_thread(self._find_game) is None:
            await self.close(Close.NOT_FOUND)
            return
        match message:
            case protocol.Command():
                await self._run_command(message)
            case protocol.EntryLock():
                await run_in_thread(
                    hosting.set_entry_locked, self.game_id, locked=message.data.locked
                )
            case protocol.Pause():
                await run_in_thread(hosting.set_paused, self.game_id, paused=message.data.paused)
            case protocol.PlayerRemove():
                await run_in_thread(hosting.remove_player, self.game_id, message.data.player)

    async def send_state(self, public: dict[str, Any] | None = None) -> None:
        public = public or await run_in_thread(selectors.public_state, self.game_id)
        await self.send_message("state", public)
        await self._send_info()

    async def host_info(self, event: dict[str, Any]) -> None:
        """Group the updates that arrive close together into one."""
        if self.pending_info is None or self.pending_info.done():
            self.pending_info = asyncio.create_task(self._send_info_later())

    async def player_reaction(self, event: dict[str, Any]) -> None:
        now = time.monotonic()
        is_full = len(self.shown_reactions) == MAX_REACTIONS_PER_SECOND
        if is_full and now - self.shown_reactions[0] < 1:
            return
        self.shown_reactions.append(now)
        with suppress(OSError):
            await self.send_message("reaction", {"reaction": event["reaction"]})

    async def _send_info_later(self) -> None:
        await asyncio.sleep(HOST_INFO_DELAY)
        # Changes that arrive during the query must start a new update.
        self.pending_info = None
        # The teacher may have closed the page in the meantime.
        with suppress(OSError):
            await self._send_info()

    async def _send_info(self) -> None:
        await self.send_message("host", await run_in_thread(selectors.host_info, self.game_id))

    async def _run_command(self, message: protocol.Command) -> None:
        action = {
            "game.start": Action.START,
            "question.close": Action.CLOSE,
            "game.next": Action.NEXT,
            "game.end": Action.END,
        }[message.type]
        try:
            await run_in_thread(
                hosting.run_command,
                self.game_id,
                action,
                seen_version=message.data.state_version,
            )
        except StaleCommand:
            await self.send_error("stale_state")
            await self.send_state()
        except InvalidTransition:
            await self.send_error("invalid_transition")

    def _find_game(self) -> Game | None:
        user = User.objects.filter(pk=self.scope["user"].pk, is_active=True).first()  # type: ignore[union-attr]
        if user is None:
            return None
        public_id = self.scope["url_route"]["kwargs"]["game_id"]
        return selectors.games_of(user).filter(public_id=public_id).first()


class GuestHostConsumer(HostConsumer):
    """The big screen of a visitor: only the browser that created the game opens it."""

    access = Access.PUBLIC

    def _find_game(self) -> Game | None:
        game = selectors.find_guest_game(self.scope["session"].get(GUEST_GAME))
        is_right = game and game.public_id == self.scope["url_route"]["kwargs"]["game_id"]
        return game if is_right else None
