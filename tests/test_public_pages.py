"""What search engines, messaging apps and phones learn about the site."""

import re
import struct
from html import unescape
from pathlib import Path
from uuid import UUID

import pytest
from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import Client
from django.urls import reverse
from pytest_django import Settings

from apps.accounts import browsers, devices
from apps.core.lessons import all_lessons
from apps.core.public_pages import PUBLIC_PAGES
from apps.core.stored_data import STORED_ITEMS
from apps.games.consumers import PLAYER_COOKIE
from tests.test_production import PUBLIC_VIEWS

pytestmark = pytest.mark.django_db

INDEXED = [name for name, page in PUBLIC_PAGES.items() if page.is_indexed]
# These public addresses show something of one player, or are not pages for people.
WITHOUT_DESCRIPTION = {
    "accounts:login_code",
    "core:manifest",
    "core:worker",
    "core:offline",
    "core:robots",
    "core:sitemap",
    "games:play",
    "games:report",
    "practice:finish",
    "practice:go_on",
    "practice:question",
    "practice:report",
    # Their title and description come from the lesson.
    "practice:level_lessons",
    "practice:lesson",
    "games:report_game",
    "practice:retry",
    "games:guest_host",
    "games:guest_qr_code",
    "practice:summary",
    "technique/login/",
}


def meta(page: str, name: str) -> str:
    found = re.findall(rf'<meta (?:name|property)="{name}" content="([^"]*)">', page)
    assert len(found) == 1, name
    return unescape(found[0])


def title_of(page: str) -> str:
    found = re.search(r"<title>(.*?)</title>", page, re.DOTALL)
    assert found
    return unescape(found[1])


def png_size(name: str) -> tuple[int, int]:
    path = finders.find(name)
    assert path
    width, height = struct.unpack(">II", Path(path).read_bytes()[16:24])
    return width, height


def test_every_public_page_has_its_own_title_and_description() -> None:
    assert set(PUBLIC_PAGES) == PUBLIC_VIEWS - WITHOUT_DESCRIPTION
    assert len({page.title for page in PUBLIC_PAGES.values()}) == len(PUBLIC_PAGES)
    assert len({page.description for page in PUBLIC_PAGES.values()}) == len(PUBLIC_PAGES)
    # Search engines cut longer texts.
    assert all(len(page.description) <= 160 for page in PUBLIC_PAGES.values())


@pytest.mark.parametrize("name", INDEXED)
def test_an_indexed_page_describes_itself(client: Client, settings: Settings, name: str) -> None:
    settings.PUBLIC_BASE_URL = "https://site.example.test"
    address = f"https://site.example.test{reverse(name)}"
    response = client.get(reverse(name))
    page = response.text
    assert response.status_code == 200
    assert "X-Robots-Tag" not in response.headers
    assert title_of(page) == f"{PUBLIC_PAGES[name].title} – Nom du site"
    assert meta(page, "og:title") == PUBLIC_PAGES[name].title
    assert meta(page, "description") == meta(page, "og:description")
    assert meta(page, "description") == PUBLIC_PAGES[name].description
    assert meta(page, "og:url") == address
    assert f'<link rel="canonical" href="{address}">' in page
    assert meta(page, "og:image") == "https://site.example.test/static/img/share.png"


@pytest.mark.parametrize(
    "name",
    ["accounts:login", "accounts:password_reset", "core:community_rules"],
)
def test_other_public_pages_have_the_announced_title(client: Client, name: str) -> None:
    page = client.get(reverse(name)).text
    assert title_of(page) == f"{PUBLIC_PAGES[name].title} – Nom du site"
    assert 'rel="canonical"' not in page


def test_the_picture_of_a_shared_link_has_the_announced_size(client: Client) -> None:
    page = client.get("/").text
    announced = (int(meta(page, "og:image:width")), int(meta(page, "og:image:height")))
    assert png_size("img/share.png") == announced == (1200, 630)
    path = finders.find("img/share.png")
    # WhatsApp ignores heavy pictures.
    assert path
    assert Path(path).stat().st_size < 300_000


def test_search_engines_find_only_the_sitemap(client: Client, settings: Settings) -> None:
    settings.PUBLIC_BASE_URL = "https://site.example.test"
    robots = client.get("/robots.txt")
    assert robots.headers["Content-Type"].startswith("text/plain")
    assert "Sitemap: https://site.example.test/sitemap.xml" in robots.text
    response = client.get("/sitemap.xml")
    assert response.headers["Content-Type"].startswith("application/xml")
    addresses = re.findall(r"<url><loc>(.*?)</loc></url>", response.text)
    fixed = [f"https://site.example.test{reverse(name)}" for name in INDEXED]
    assert addresses[: len(fixed)] == fixed
    # The five levels, then their lessons.
    assert len(addresses) == len(fixed) + 5 + len(all_lessons())


@pytest.mark.parametrize(
    "url",
    [
        "/connexion/",
        "/inscription/",
        "/communaute/",
        "/communaute/regles/",
        "/espace/",
        "/administration/reglages/",
        "/inconnu/",
        "/?page=2",
    ],
)
def test_other_addresses_refuse_search_engines(client: Client, url: str) -> None:
    assert client.get(url).headers["X-Robots-Tag"] == "noindex, nofollow"


def test_a_signed_in_teacher_and_a_game_stay_out(teacher_client: Client, client: Client) -> None:
    for url in ("/espace/", "/questions/", "/quiz/", "/communaute/"):
        assert teacher_client.get(url).headers["X-Robots-Tag"] == "noindex, nofollow"
    for name, value in (("games:join", "123456"), ("games:play", UUID(int=1))):
        url = reverse(name, args=[value])
        assert client.get(url).headers["X-Robots-Tag"] == "noindex, nofollow"


def test_a_phone_can_put_the_site_on_its_home_screen(client: Client) -> None:
    page = client.get("/").text
    assert 'rel="apple-touch-icon" href="/static/img/icons/apple-180.png"' in page
    assert 'rel="manifest" href="/site.webmanifest"' in page
    assert png_size("img/icons/apple-180.png") == (180, 180)
    manifest = client.get("/site.webmanifest").json()
    assert (manifest["name"], manifest["lang"]) == ("Nom du site", "fr")
    for icon in manifest["icons"]:
        width, height = png_size(icon["src"].removeprefix("/static/"))
        assert icon["sizes"] == f"{width}x{height}"


def test_the_privacy_page_lists_everything_that_is_stored(client: Client) -> None:
    """The names in the code are exactly the names of the table."""
    page = client.get("/confidentialite/").text
    listed = {name.strip() for item in STORED_ITEMS for name in item.name.split(",")}
    memory = finders.find("js/memory.js")
    sound = finders.find("js/live/sound.js")
    assert memory
    assert sound
    names = set(re.findall(r'"(mej-[a-z]+)"', Path(memory).read_text())) - {"mej-essai"}
    names |= {f"sound-{name}" for name in re.findall(r'read\("(\w+)"\)', Path(sound).read_text())}
    names |= {
        settings.SESSION_COOKIE_NAME,
        settings.CSRF_COOKIE_NAME,
        PLAYER_COOKIE,
        browsers.COOKIE,
        devices.COOKIE,
    }
    assert listed == names
    assert all(item.duration in unescape(page) for item in STORED_ITEMS)
    assert "googletagmanager" not in page
