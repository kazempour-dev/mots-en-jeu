"""Announce changes to the connected browsers, always after the database commit."""

from collections.abc import Mapping
from typing import Any

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction


def players_group(game_id: int) -> str:
    return f"game-{game_id}-players"


def hosts_group(game_id: int) -> str:
    return f"game-{game_id}-hosts"


def state_changed(game_id: int) -> None:
    transaction.on_commit(lambda: _send_state(game_id))


def host_info_changed(game_id: int) -> None:
    """The lobby, the number of answers or the feedback changed."""
    transaction.on_commit(lambda: _send(hosts_group(game_id), {"type": "host.info"}))


def player_removed(game_id: int, player_id: int) -> None:
    event = {"type": "player.removed", "player_id": player_id}
    transaction.on_commit(lambda: _send(players_group(game_id), event))


def reaction_sent(game_id: int, reaction: str) -> None:
    event = {"type": "player.reaction", "reaction": str(reaction)}
    transaction.on_commit(lambda: _send(hosts_group(game_id), event))


def _send_state(game_id: int) -> None:
    from apps.games.selectors import personal_states, public_state

    # Computed once here, instead of once per connected player.
    public = public_state(game_id)
    event = {"type": "game.state", "public": public}
    _send(hosts_group(game_id), event)
    personal = personal_states(game_id, public["state"], public["position"])
    # The messages between processes only accept text as keys.
    event["players"] = {str(player_id): state for player_id, state in personal.items()}
    _send(players_group(game_id), event)


def _send(group: str, event: Mapping[str, Any]) -> None:
    layer = get_channel_layer()
    if layer is None:
        raise ImproperlyConfigured("CHANNEL_LAYERS is missing.")
    async_to_sync(layer.group_send)(group, dict(event))
