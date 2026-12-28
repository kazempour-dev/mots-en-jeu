"""The galaxy of words: where it moves, how it stops and that it never disturbs a game."""

import gzip
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, expect
from pytest_django.live_server_helper import LiveServer

from apps.accounts.models import User
from apps.games.domain.modes import Mode
from tests.browser import SCREENSHOTS, check_page, sign_in
from tests.factories import create_references, make_game
from tests.test_e2e_live import join

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

STOP, GO = "Arrêter les animations", "Relancer les animations"
# A checksum of the picture is enough to see that something moved.
PIXELS = "document.querySelector('#sky').toDataURL()"


@pytest.fixture
def page(browser: Browser, live_server: LiveServer) -> Iterator[Page]:
    context = browser.new_context(base_url=live_server.url, viewport={"width": 390, "height": 780})
    problems: list[str] = []
    context.on("weberror", lambda error: problems.append(str(error.error)))
    yield context.new_page()
    context.close()
    assert problems == []


def expect_sky(page: Page, state: str) -> None:
    expect(page.locator("#sky")).to_have_attribute("data-state", state, timeout=10000)


def is_moving(page: Page) -> bool:
    before = page.evaluate(PIXELS)
    page.wait_for_timeout(400)
    return bool(page.evaluate(PIXELS) != before)


def test_the_script_stays_small() -> None:
    folder = Path("static/js")
    files = [folder / "sky.js", folder / "home.js", folder / "live/effects.js"]
    assert sum(len(gzip.compress(file.read_bytes())) for file in files) <= 15_000


def test_home_moves_and_one_button_stops_everything(page: Page) -> None:
    page.goto("/")
    expect_sky(page, "moving")
    assert page.locator("#sky").get_attribute("data-letters") == "25"
    assert is_moving(page)
    expect(page.locator(".demo__card.is-answered")).to_be_visible(timeout=5000)
    page.get_by_role("button", name=STOP).click()
    expect_sky(page, "stopped")
    assert not is_moving(page)
    shown = page.locator(".demo__card.is-shown").inner_text()
    page.wait_for_timeout(3500)
    assert page.locator(".demo__card.is-shown").inner_text() == shown
    page.get_by_role("button", name=GO).click()
    expect_sky(page, "moving")

    # Out of view, nothing is computed. Coming back starts it again.
    page.set_viewport_size({"width": 390, "height": 300})
    page.evaluate("scrollTo(0, document.body.scrollHeight)")
    expect_sky(page, "stopped")
    expect(page.locator("[data-appears]").last).not_to_have_class("is-waiting")
    page.evaluate("scrollTo(0, 0)")
    expect_sky(page, "moving")
    page.set_viewport_size({"width": 1280, "height": 800})
    expect(page.locator("#sky")).to_have_attribute("data-letters", "60")
    # The code can be typed at any time.
    page.get_by_label("Code PIN de la partie").fill("123456")
    expect(page.get_by_label("Code PIN de la partie")).to_have_value("123456")


@pytest.mark.parametrize("reason", ["calm", "saving"])
def test_a_still_picture_for_people_and_devices_that_need_it(
    browser: Browser, live_server: LiveServer, reason: str
) -> None:
    context = browser.new_context(
        base_url=live_server.url, reduced_motion="reduce" if reason == "calm" else "no-preference"
    )
    if reason == "saving":
        context.add_init_script(
            "Object.defineProperty(navigator, 'connection', {value: {saveData: true}})"
        )
    page = context.new_page()
    page.goto("/")
    expect_sky(page, "still")
    # The picture is drawn again once, when the font gives the page its final height.
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    assert not is_moving(page)
    # Letters are drawn, not only an empty picture.
    empty = "(() => { const c = document.createElement('canvas'); const s = document.querySelector"
    empty += "('#sky'); c.width = s.width; c.height = s.height; return c.toDataURL(); })()"
    assert page.evaluate(PIXELS) != page.evaluate(empty)
    if reason == "calm":
        expect(page.get_by_role("button", name=STOP)).to_be_hidden()
        expect(page.locator(".is-answered")).to_have_count(0)
    context.close()


@pytest.mark.parametrize("mode", [Mode.CLASSIQUE, Mode.EVALUATION])
def test_the_sky_of_a_game(browser: Browser, live_site: str, teacher: User, mode: Mode) -> None:
    create_references()
    quiz = make_game(teacher, {"statement": "Question test 1"}).quiz
    assert quiz
    size = {"width": 1280, "height": 720}
    context = browser.new_context(base_url=live_site, viewport=size)  # type: ignore[arg-type]
    host, phone = context.new_page(), browser.new_page(base_url=live_site)
    sign_in(host, teacher)
    expect(host.locator("#sky")).to_have_count(0)
    host.goto(f"/quiz/{quiz.pk}/lancer/")
    host.get_by_label("Mode de jeu").select_option(value=mode.value)
    host.get_by_role("button", name="Lancer la partie").click()
    expect_sky(host, "moving")
    join(phone, host.locator(".lobby__pin").inner_text()[-7:], "Alice")
    expect(phone.locator("#sky")).to_have_count(0)
    host.wait_for_timeout(4500)
    host.screenshot(path=SCREENSHOTS / f"ciel-attente-{mode.value}.png")

    host.get_by_role("button", name="Commencer").click()
    expect(phone.get_by_role("button", name="Choix B")).to_be_visible(timeout=15000)
    expect(host.locator("#sky")).to_be_hidden()
    expect_sky(host, "stopped")
    phone.get_by_role("button", name="Choix B").click()
    following = host.locator('[data-command="game.next"]:visible')
    expect(following).to_be_visible(timeout=20000)
    expect(host.locator("#sky")).to_be_hidden()
    following.click()
    if mode.is_competitive:
        expect(host.locator('[data-screen="LEADERBOARD"]')).to_be_visible()
        expect(host.locator("#sky")).to_be_hidden()
        following.click()
        expect(host.locator('[data-screen="FINISHED"]')).to_be_visible(timeout=15000)
        expect_sky(host, "moving")
        host.wait_for_timeout(9500)
        host.screenshot(path=SCREENSHOTS / "ciel-podium.png")
        check_page(host, "ciel-podium-controle")
    else:
        # Nothing distracts at the end of an assessment.
        expect(host.locator('[data-screen="ASSESSMENT_OVER"]')).to_be_visible(timeout=15000)
        expect(host.locator("#sky")).to_be_hidden()
    phone.close()
    context.close()
