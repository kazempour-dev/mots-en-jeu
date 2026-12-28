"""Production settings with placeholders, only to collect static files in the image."""

import os

for name in (
    "SECRET_KEY",
    "PUBLIC_BASE_URL",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_HOST",
    "REDIS_URL",
    "DEFAULT_FROM_EMAIL",
):
    os.environ.setdefault(name, "build")

from config.settings.prod import *  # noqa: E402, F403
