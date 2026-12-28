"""The same rule for WebSockets as for pages: a consumer that declares nothing is closed."""

from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from channels.db import database_sync_to_async
from django.urls import URLPattern

from apps.core.permissions import Access, is_allowed

NOT_AUTHENTICATED = 4401
NOT_FOUND = 4404

type Application = Callable[..., Awaitable[None]]


def close_undeclared(patterns: Sequence[URLPattern]) -> list[URLPattern]:
    for pattern in patterns:
        pattern.callback = _guard(pattern.callback)
    return list(patterns)


def _guard(application: Any) -> Application:
    access: Access | None = getattr(application.consumer_class, "access", None)

    async def guarded(scope: dict[str, Any], receive: Any, send: Any) -> None:
        code = None
        # Two hundred players may arrive together: nothing to ask the database for them.
        if access is not Access.PUBLIC:
            code = await database_sync_to_async(_reason_to_refuse)(scope, access)
        if code is None:
            await application(scope, receive, send)
            return
        # Accepted first: a browser cannot read the reason of a refused connection.
        await receive()
        await send({"type": "websocket.accept"})
        await send({"type": "websocket.close", "code": code})

    guarded.consumer_class = application.consumer_class  # type: ignore[attr-defined]
    return guarded


def _reason_to_refuse(scope: dict[str, Any], access: Access | None) -> int | None:
    user = scope["user"]
    if not user.is_authenticated or not user.has_passed_two_steps(scope["session"]):
        return NOT_AUTHENTICATED
    return None if is_allowed(user, access) else NOT_FOUND
