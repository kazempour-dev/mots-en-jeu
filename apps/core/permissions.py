from collections.abc import Callable
from functools import wraps
from typing import TYPE_CHECKING

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse

if TYPE_CHECKING:
    # core must not depend on accounts at runtime.
    from apps.accounts.models import User

View = Callable[..., HttpResponse]


def current_user(request: HttpRequest) -> "User":
    """Return the signed-in user, for views that require one."""
    if not request.user.is_authenticated:
        raise PermissionDenied
    return request.user


def admin_required(view: View) -> View:
    @wraps(view)
    def wrapper(request: HttpRequest, *args: object, **kwargs: object) -> HttpResponse:
        if not current_user(request).is_admin:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return login_required(wrapper)
