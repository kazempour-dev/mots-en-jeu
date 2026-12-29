import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest
import uvicorn
from django.contrib.staticfiles.handlers import ASGIStaticFilesHandler
from django.core.cache import cache
from django.db import connection
from django.test import Client
from django.utils import timezone
from playwright.sync_api import Browser, Playwright, sync_playwright
from pytest_django import Settings

from apps.accounts.models import TWO_STEPS_PASSED, Role, User
from apps.games import clock
from config.asgi import application, django_application

PASSWORD = "Mot-de-passe-test-1"
PORT = 8765


@pytest.fixture(autouse=True)
def _empty_cache() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


# Shared with a pretended authenticator app.
TOTP_KEY = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"


def skip_tour(user: User) -> None:
    """The guided tour and the offer of a second step would come first in every browser test."""
    user.tour_seen_at = user.two_steps_offered_at = timezone.now()
    user.save()


def create_account(role: Role, *, two_steps: bool = False) -> User:
    user = User.objects.create_user(f"{role}@example.test", f"{role.label} Test", PASSWORD, role)
    skip_tour(user)
    if two_steps:
        user.totp_key, user.two_steps_since = TOTP_KEY, timezone.now()
        user.save()
    return user


def sign_in(user: User) -> Client:
    """A client that already gave the password and, when needed, the code."""
    client = Client()
    client.force_login(user)
    session = client.session
    session[TWO_STEPS_PASSED] = True
    session.save()
    return client


@pytest.fixture
def owner(db: None) -> User:
    return create_account(Role.OWNER, two_steps=True)


@pytest.fixture
def owner_client(owner: User) -> Client:
    return sign_in(owner)


@pytest.fixture
def contributor(db: None) -> User:
    return create_account(Role.CONTRIBUTOR)


@pytest.fixture
def contributor_client(contributor: User) -> Client:
    return sign_in(contributor)


@pytest.fixture
def admin_user(db: None) -> User:
    user = User.objects.create_user("admin@example.test", "Admin Test", PASSWORD, role=Role.ADMIN)
    skip_tour(user)
    user.totp_key, user.two_steps_since = TOTP_KEY, timezone.now()
    user.save()
    return user


@pytest.fixture
def teacher(db: None) -> User:
    user = User.objects.create_user("prof@example.test", "Prof Test", PASSWORD)
    skip_tour(user)
    return user


@pytest.fixture
def admin_client(admin_user: User) -> Client:
    return sign_in(admin_user)


@pytest.fixture
def teacher_client(teacher: User) -> Client:
    client = Client()
    client.force_login(teacher)
    return client


@pytest.fixture(scope="session")
def playwright() -> Iterator[Playwright]:
    with sync_playwright() as playwright:
        yield playwright


@pytest.fixture(scope="session")
def browser(playwright: Playwright) -> Iterator[Browser]:
    instance = playwright.chromium.launch()
    yield instance
    instance.close()


@pytest.fixture(scope="session")
def webkit(playwright: Playwright) -> Iterator[Browser]:
    """The engine of Safari, so of every browser on an iPhone."""
    instance = playwright.webkit.launch()
    yield instance
    instance.close()


async def _application(scope: Any, receive: Any, send: Any) -> None:
    # The production application leaves static files to WhiteNoise, which needs a built image.
    target = ASGIStaticFilesHandler(django_application) if scope["type"] == "http" else application
    await target(scope, receive, send)


@pytest.fixture
def live_site(transactional_db: None, settings: Settings) -> Iterator[str]:
    """The real ASGI server and the real game clock, on the test database."""
    settings.GAME_COUNTDOWN_SECONDS = 3.0
    settings.ROOT_URLCONF = "tests.urls_with_media"
    config = uvicorn.Config(
        _application, host="127.0.0.1", port=PORT, lifespan="off", log_level="warning"
    )
    server = uvicorn.Server(config)
    stop = threading.Event()

    def run_clock() -> None:
        while not stop.wait(clock.TICK_SECONDS):
            clock.announce_questions()
            clock.close_due_questions()
            clock.move_games_on()
            clock.close_completed_questions()
        connection.close()

    threads = [threading.Thread(target=server.run), threading.Thread(target=run_clock)]
    for thread in threads:
        thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://localhost:{PORT}"
    stop.set()
    server.should_exit = True
    for thread in threads:
        thread.join(timeout=15)
