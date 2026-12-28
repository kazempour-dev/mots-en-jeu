from functools import cache
from typing import Any

from django.core.cache.backends.redis import RedisCache, RedisCacheClient


@cache
def _shared_client(servers: tuple[str, ...]) -> RedisCacheClient:
    return RedisCacheClient(list(servers))


class SharedRedisCache(RedisCache):
    """Keeps its connections to Redis.

    On an asynchronous server, Django makes a new cache, so a new connection, for every page.
    """

    _servers: list[str]

    @property
    def _cache(self) -> Any:
        return _shared_client(tuple(self._servers))
