from typing import Any

from django.http import HttpRequest
from django.utils.functional import SimpleLazyObject

from apps.core.selectors import get_displayed_settings


def site(request: HttpRequest) -> dict[str, Any]:
    # Not "site": the login view of Django already uses that name.
    return {"site_settings": SimpleLazyObject(get_displayed_settings)}
