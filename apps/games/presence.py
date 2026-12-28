"""Which players are connected, kept in Redis because it can be lost without harm.

Each connection has an expiry time. A ping moves it forward, and closing the connection
leaves a short grace, so that a brief network cut does not close a question too early.
"""

import time
from functools import cache

import redis
from django.conf import settings

# 10 seconds without a ping mean that the player is gone, then 5 seconds to come back.
GRACE_SECONDS = 5
PING_LIFETIME = 10 + GRACE_SECONDS
KEY_LIFETIME = 24 * 60 * 60


@cache
def _redis() -> redis.Redis:
    return redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)


def _key(game_id: int) -> str:
    return f"quiz:presence:{game_id}"


def mark_connected(game_id: int, player_id: int, connection: str) -> None:
    _expire_in(game_id, player_id, connection, PING_LIFETIME)


def mark_disconnected(game_id: int, player_id: int, connection: str) -> None:
    _expire_in(game_id, player_id, connection, GRACE_SECONDS)


def present_players(game_id: int) -> set[int]:
    """Players who are connected or still within the grace period."""
    members = _redis().zrangebyscore(_key(game_id), time.time(), "+inf")
    return {int(str(member).partition(":")[0]) for member in members}


def _expire_in(game_id: int, player_id: int, connection: str, seconds: int) -> None:
    now = time.time()
    key = _key(game_id)
    pipeline = _redis().pipeline()
    pipeline.zremrangebyscore(key, 0, now)
    pipeline.zadd(key, {f"{player_id}:{connection}": now + seconds})
    pipeline.expire(key, KEY_LIFETIME)
    pipeline.execute()
