"""The installed application: what it says about itself, and what its service worker may keep."""

import re

import pytest
from django.test import Client
from django.urls import reverse

from apps.core.models import SiteSettings

pytestmark = pytest.mark.django_db


def test_the_manifest_describes_an_application(client: Client) -> None:
    manifest = client.get("/site.webmanifest").json()
    assert (manifest["id"], manifest["scope"], manifest["display"]) == ("/", "/", "standalone")
    assert [item["name"] for item in manifest["shortcuts"]] == [
        "Rejoindre une partie",
        "S'entraîner",
    ]
    for item in manifest["shortcuts"]:
        assert client.get(item["url"]).status_code == 200
    assert {item["form_factor"] for item in manifest["screenshots"]} == {"narrow", "wide"}


def test_the_worker_is_always_asked_for_again(client: Client) -> None:
    response = client.get(reverse("core:worker"))
    assert response.headers["Cache-Control"] == "no-cache"
    assert response.headers["Content-Type"].startswith("text/javascript")
    assert "mej-app-" in response.text


def test_the_worker_keeps_only_versioned_files(client: Client) -> None:
    script = client.get(reverse("core:worker")).text
    found = re.search(r"const VERSIONED = /(.+)/;", script)
    assert found
    pattern = re.compile(found[1].replace(r"\/", "/"))
    for kept in ("css/site.0123456789ab.css", "js/live/player.0123456789ab.js"):
        assert pattern.search(f"/static/{kept}")
    for never in (
        "/static/css/site.css",
        "/static/audio/lobby.0123456789ab.mp3",
        "/media/images/x.0123456789ab.png",
        "/entrainement/question/",
        "/partie/css/site.0123456789ab.css",
    ):
        assert not pattern.search(never)
    assert 'request.method !== "GET"' in script


def test_the_page_without_connection_is_the_same_for_everybody(
    client: Client, teacher_client: Client
) -> None:
    url = reverse("core:offline")
    assert client.get(url).text == teacher_client.get(url).text


def test_the_owner_can_switch_the_worker_off(owner_client: Client, client: Client) -> None:
    url = reverse("core:site_settings_section", args=["application"])
    assert owner_client.get(url).status_code == 200
    assert owner_client.post(url, {}).status_code == 302
    assert not SiteSettings.objects.get().app_is_on
    script = client.get(reverse("core:worker")).text
    assert "registration.unregister()" in script
    assert "fetch" not in script
    assert '<meta name="service-worker" content="">' in client.get("/").text


def test_an_administrator_cannot_switch_it(admin_client: Client) -> None:
    url = reverse("core:site_settings_section", args=["application"])
    admin_client.post(url, {})
    assert SiteSettings.objects.get().app_is_on
