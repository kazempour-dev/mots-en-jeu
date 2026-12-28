"""Local development. Never use on a server."""

from config.settings.base import *  # noqa: F403
from config.settings.base import TEMPLATES

DEBUG = True
# Show template changes without restarting the server.
TEMPLATES[0]["APP_DIRS"] = False
TEMPLATES[0]["OPTIONS"]["loaders"] = [  # type: ignore[index]
    "django.template.loaders.filesystem.Loader",
    "django.template.loaders.app_directories.Loader",
]
