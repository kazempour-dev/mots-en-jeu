"""Automated tests."""

import tempfile
from pathlib import Path

from config.settings.base import *  # noqa: F403
from config.settings.base import CACHES, CHANNEL_LAYERS, DATABASES

ALLOWED_HOSTS = ["testserver", "localhost"]
PUBLIC_BASE_URL = "http://testserver"
TRUSTED_PROXY_COUNT = 0
# Fast on purpose: tests create many users.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
MEDIA_ROOT = Path(tempfile.gettempdir()) / "quiz-test-media"
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
# Tests clear the cache, so they must not share the development one.
CACHES["default"]["KEY_PREFIX"] = "quiz-test"
REDIS_URL = "redis://redis:6379/15"
CACHES["default"]["LOCATION"] = REDIS_URL
CHANNEL_LAYERS["default"]["CONFIG"]["hosts"][0]["address"] = REDIS_URL
CHANNEL_LAYERS["default"]["CONFIG"]["prefix"] = "quiz-test-live"
# Tests of the countdown set their own value.
GAME_COUNTDOWN_SECONDS = 0.0
# Pooled connections would stay open and block the removal of the test database.
DATABASES["default"]["OPTIONS"] = {}
