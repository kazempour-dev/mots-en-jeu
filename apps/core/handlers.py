"""How a page is computed by the asynchronous server.

Django crosses between the event loop and a thread for each middleware, which costs more than most
pages of this site: with 200 players who join together, it was the slowest part of the server.
Every view here is synchronous, so the whole page is computed in one thread, in one go.
"""

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from channels.db import database_sync_to_async
from django import setup
from django.core.handlers.asgi import ASGIHandler

# More threads would only wait for each other, because Python runs one at a time.
_threads = ThreadPoolExecutor(max_workers=16, thread_name_prefix="page")


class OneThreadHandler(ASGIHandler):
    def load_middleware(self, is_async: bool = False) -> None:
        """Prepare the synchronous version of every middleware."""
        super().load_middleware(is_async=False)

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        # Django creates new threads for each request, to separate the synchronous parts of
        # asynchronous views. There are none here: the pages run in the threads above.
        await self.handle(scope, receive, send)

    async def get_response_async(self, request: Any) -> Any:
        in_thread = database_sync_to_async(
            self.get_response, thread_sensitive=False, executor=_threads
        )
        return await in_thread(request)


def get_application() -> OneThreadHandler:
    """The same as `django.core.asgi.get_asgi_application`, with this handler."""
    setup(set_prefix=False)
    return OneThreadHandler()
