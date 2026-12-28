"""Who may open a page or a WebSocket. A page that declares nothing is closed to everybody."""

from collections.abc import Callable
from enum import Enum
from typing import TYPE_CHECKING, Any

from django.core.exceptions import PermissionDenied
from django.http import HttpRequest

if TYPE_CHECKING:
    # core must not depend on accounts at runtime.
    from apps.accounts.models import User


class Access(Enum):
    """The declaration of a page or a WebSocket."""

    # For WebSockets only. A public page uses Django's `login_not_required` instead.
    PUBLIC = "public"
    SIGNED_IN = "signed_in"
    TEACHER = "teacher"
    ADMIN = "admin"
    OWNER = "owner"


def current_user(request: HttpRequest) -> "User":
    """Return the signed-in user, for views that require one."""
    if not request.user.is_authenticated:
        raise PermissionDenied
    return request.user


def is_allowed(user: "User", access: Access | None) -> bool:
    match access:
        case Access.SIGNED_IN:
            return True
        case Access.TEACHER:
            return user.is_teacher
        case Access.ADMIN:
            return user.is_admin
        case Access.OWNER:
            return user.is_owner
        case _:
            return False


def _declare[V: Callable[..., Any]](access: Access) -> Callable[[V], V]:
    def decorate(view: V) -> V:
        view.access = access  # type: ignore[attr-defined]
        return view

    return decorate


def before_two_steps[V: Callable[..., Any]](view: V) -> V:
    """Mark the few pages that somebody needs to finish signing in."""
    view.before_two_steps = True  # type: ignore[attr-defined]
    return view


# These decorators only write the declaration down. `AccessMiddleware` checks it.
signed_in_required = _declare(Access.SIGNED_IN)
teacher_required = _declare(Access.TEACHER)
admin_required = _declare(Access.ADMIN)
owner_required = _declare(Access.OWNER)
