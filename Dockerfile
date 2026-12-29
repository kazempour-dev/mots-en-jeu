FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM python:3.13.18-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS base
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH=/opt/venv/bin:$PATH
COPY --from=uv /uv /usr/local/bin/uv
RUN useradd --uid 1000 --create-home app
WORKDIR /app
COPY pyproject.toml uv.lock ./

FROM base AS dev
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
RUN uv sync --frozen --no-cache
USER app

FROM dev AS e2e
USER root
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
# Playwright's bundled Node.js needs libatomic.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && playwright install --with-deps --only-shell chromium webkit \
    && rm -rf /var/lib/apt/lists/*
USER app

FROM base AS prod
RUN uv sync --frozen --no-dev --no-cache
COPY . .
# collectstatic needs settings to load, not real secrets.
RUN DJANGO_SETTINGS_MODULE=config.settings.build python manage.py collectstatic --noinput
# The volume of media files takes its owner from this folder.
RUN mkdir media && chown app media
ENV DJANGO_SETTINGS_MODULE=config.settings.prod
USER app
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--log-level", "warning", "--no-server-header", "--ws-max-size", "8192"]

# Static files have the same version as the application, because they come from its image.
FROM caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 AS proxy
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY deploy/unavailable.html /srv/unavailable.html
COPY --from=prod /app/staticfiles /srv/static
