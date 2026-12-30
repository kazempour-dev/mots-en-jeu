"""Production, behind an HTTPS reverse proxy."""

from config import env
from config.settings.base import *  # noqa: F403

DEFAULT_FROM_EMAIL = env.required("DEFAULT_FROM_EMAIL")
EMAIL_USE_TLS = env.boolean("EMAIL_USE_TLS", True)

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = env.integer("SECURE_HSTS_SECONDS", 3600)
# The domain may host other sites, so HSTS must not cover subdomains or be preloaded.
# Kept short for the first month after launch, then raised to a year through `.env` (deployment.md).
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]

DISPLAYED_SETTINGS_SECONDS = 1.0

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "config.storage.StaticStorage"},
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    # Robots try the server's address all day. They get a 400 answer, without a long message here.
    "loggers": {"django.security.DisallowedHost": {"handlers": [], "propagate": False}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
