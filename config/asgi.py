import os

from apps.core.handlers import get_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")
# Must run before the imports below, which need the Django applications.
django_application = get_application()

from channels.auth import AuthMiddlewareStack  # noqa: E402
from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402
from django.conf import settings  # noqa: E402
from django.contrib.staticfiles.handlers import ASGIStaticFilesHandler  # noqa: E402

from apps.core.websockets import close_undeclared  # noqa: E402
from apps.games.routing import websocket_urlpatterns  # noqa: E402

application = ProtocolTypeRouter(
    {
        # In production, the reverse proxy serves the static files.
        "http": ASGIStaticFilesHandler(django_application)
        if settings.DEBUG
        else django_application,
        "websocket": AllowedHostsOriginValidator(
            AuthMiddlewareStack(URLRouter(close_undeclared(websocket_urlpatterns)))  # type: ignore[arg-type]
        ),
    }
)
