"""What protects the real site: its settings, its static files and what it forgets."""

import re
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.test import override_settings
from django.urls import URLPattern, URLResolver, get_resolver
from django.utils import timezone

from apps.games import clock

# Everything a visitor can open without an account. A new name here must be on purpose.
PUBLIC_VIEWS = {
    "core:home",
    "core:legal_notice",
    "core:privacy",
    "core:preferences",
    "core:robots",
    "core:sitemap",
    "core:manifest",
    "core:worker",
    "core:offline",
    "core:install",
    "core:community_rules",
    "accounts:confirm_registration",
    "accounts:register",
    "accounts:registration_sent",
    "accounts:accept_invitation",
    "accounts:login",
    "accounts:login_code",
    "accounts:password_reset",
    "accounts:password_reset_confirm",
    "accounts:password_reset_done",
    "questions:credits",
    "games:enter_pin",
    "games:guest_host",
    "games:guest_new",
    "games:guest_qr_code",
    "games:join",
    "games:play",
    "games:report",
    "games:report_game",
    "practice:choose",
    "practice:lessons",
    "practice:level_lessons",
    "practice:lesson",
    "practice:finish",
    "practice:go_on",
    "practice:question",
    "practice:report",
    "practice:retry",
    "practice:summary",
    # Only sends the visitor to the ordinary login page.
    "technique/login/",
}


def list_views(
    patterns: list[URLPattern | URLResolver], app: str = ""
) -> Iterator[tuple[str, URLPattern]]:
    for item in patterns:
        if isinstance(item, URLResolver):
            if item.app_name != "admin":
                yield from list_views(item.url_patterns, f"{item.app_name}:")
        else:
            yield f"{app}{item.name}" if item.name else str(item.pattern), item


def test_only_the_expected_pages_are_public() -> None:
    views = dict(list_views(get_resolver().url_patterns))
    public = {
        name for name, item in views.items() if not getattr(item.callback, "login_required", True)
    }
    assert public == PUBLIC_VIEWS


def test_scripts_import_each_other_by_their_versioned_name(tmp_path: Path) -> None:
    storages = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "config.storage.StaticStorage"},
    }
    with override_settings(STATIC_ROOT=tmp_path, STORAGES=storages):
        call_command("collectstatic", interactive=False, verbosity=0)
    (player,) = (tmp_path / "js" / "live").glob("player.*.js")
    imports = re.findall(r'^(?:import|}).* from "([^"]+)"', player.read_text(), re.MULTILINE)
    assert imports
    for name in imports:
        assert len(name.split(".")[-2]) == 12, name
        assert (player.parent / name).is_file()


@pytest.mark.django_db
def test_the_clock_forgets_expired_sessions() -> None:
    now = timezone.now()
    for name, expiry in {
        "old": now - timedelta(minutes=1),
        "new": now + timedelta(hours=1),
    }.items():
        Session.objects.create(session_key=name, session_data="", expire_date=expiry)
    clock.forget_old_data()
    assert [session.session_key for session in Session.objects.all()] == ["new"]
