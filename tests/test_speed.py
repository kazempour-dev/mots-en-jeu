"""What keeps the site quick when a whole school arrives. The times are measured by tests/load."""

import threading
from typing import Any

import pytest
from django.core.cache import cache, caches
from django.db import connection
from django.http import HttpResponse
from django.test import AsyncRequestFactory, override_settings
from django.test.utils import CaptureQueriesContext
from pytest_django import Settings

from apps.accounts.models import User
from apps.core import selectors
from apps.core.handlers import OneThreadHandler
from apps.core.selectors import get_displayed_settings, get_site_settings
from apps.games.domain.states import Action
from apps.games.selectors import personal_state, personal_states
from tests.factories import add_player, make_game
from tests.test_game_services import answer, command


@pytest.mark.django_db
@pytest.mark.parametrize("last", [Action.START, Action.CLOSE, Action.NEXT, Action.END])
def test_states_of_all_players_are_read_together(teacher: User, last: Action) -> None:
    def play(player_count: int) -> tuple[int, dict[int, dict[str, Any]]]:
        game = make_game(teacher, {}, {})
        players = [add_player(game, f"Eleve {n}")[0] for n in range(player_count)]
        for action in (Action.START, Action.CLOSE, Action.NEXT, Action.END):
            command(game, action)
            if action is Action.START:
                for number, player in enumerate(players):
                    answer(player, 1 + number % 2, after=number / 10)
            if action is last:
                break
        with CaptureQueriesContext(connection) as queries:
            states = personal_states(game.pk, game.state, game.current_position)
        # The same as what a player who reconnects receives.
        for player in players:
            alone = personal_state(player.pk, game.state, game.current_position)
            assert alone == states[player.pk]
        assert len(states) == player_count
        return len(queries), states

    few, _ = play(2)
    many, _ = play(9)
    assert many == few


@pytest.mark.asyncio
async def test_a_page_stays_in_one_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    threads = []

    class NoticingMiddleware:
        def __init__(self, get_response: Any) -> None:
            self.get_response = get_response

        def __call__(self, request: Any) -> Any:
            threads.append(threading.current_thread().name)
            is_last = len(threads) == 2
            return HttpResponse() if is_last else self.get_response(request)

    monkeypatch.setitem(globals(), "NoticingMiddleware", NoticingMiddleware)
    here = f"{__name__}.NoticingMiddleware"
    common = "django.middleware.common.CommonMiddleware"
    with override_settings(MIDDLEWARE=[here, common, here]):
        handler = OneThreadHandler()
    response = await handler.get_response_async(AsyncRequestFactory().get("/nulle-part/"))
    assert response.status_code == 200
    assert len(threads) == 2
    assert threads[0] == threads[1]
    assert threads[0].startswith("page")


@pytest.mark.django_db
def test_displayed_settings_are_remembered_for_a_moment(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(selectors, "_displayed", None)
    now = 100.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    settings.DISPLAYED_SETTINGS_SECONDS = 1.0
    site = get_site_settings()
    site.site_name = "Nom test"
    site.save()
    assert get_displayed_settings().site_name == "Nom test"
    site.site_name = "Autre nom"
    site.save()
    assert get_displayed_settings().site_name == "Nom test"
    now = 101.0
    assert get_displayed_settings().site_name == "Autre nom"
    monkeypatch.setattr(selectors, "_displayed", None)


def test_every_page_shares_the_connections_to_the_cache() -> None:
    other = caches.create_connection("default")
    cache.set("cle-test", 1)
    assert other.get("cle-test") == 1
    clients = [made._cache for made in (other, caches["default"])]  # type: ignore[attr-defined]
    assert clients[0] is clients[1]
