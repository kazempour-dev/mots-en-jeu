"""The header on a phone, and the font of every page, in the engines of Chrome and of Safari."""

from collections.abc import Iterator
from itertools import pairwise
from typing import Any

import pytest
from playwright.sync_api import Browser, Page, expect

from apps.accounts.models import User
from apps.core.models import SiteSettings
from tests.browser import SCREENSHOTS, off_the_loop, sign_in

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

# The visible targets of the header: [top, height, left, right].
TARGETS = """() => [...document.querySelectorAll(".site-header :is(a, button, summary)")]
    .filter((one) => one.offsetWidth).map((one) => { const box = one.getBoundingClientRect();
        return [Math.round(box.top), box.height, box.left, box.right]; })"""
WIDTHS = (320, 360, 375, 390, 412, 430)


@pytest.fixture(params=["chromium", "webkit"])
def page(request: pytest.FixtureRequest, live_site: str) -> Iterator[Page]:
    name = "browser" if request.param == "chromium" else "webkit"
    engine: Browser = request.getfixturevalue(name)
    context = engine.new_context(base_url=live_site, viewport={"width": 390, "height": 760})
    yield context.new_page()
    context.close()


def read_lines(page: Page) -> list[Any]:
    targets: list[Any] = page.evaluate(TARGETS)
    assert min(height for _, height, _, _ in targets) >= 44
    return targets


def test_a_visitor_sees_two_lines(page: Page) -> None:
    is_open = {"registration_is_open": True}
    off_the_loop(lambda: SiteSettings.objects.update_or_create(pk=1, defaults=is_open))
    page.goto("/connexion/")
    expect(page.locator(".nav__account")).to_be_visible()
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 760})
        targets = read_lines(page)
        assert len(targets) == 6
        lines = sorted({top for top, _, _, _ in targets})
        assert len(lines) == 2, width
        for line in lines:
            row = sorted((left, right) for top, _, left, right in targets if top == line)
            assert row[0][0] >= 0 and row[-1][1] <= width
            for (_, right), (left, _) in pairwise(row):
                assert left >= right, f"Two targets cover each other at {width} px"
        height = page.locator(".site-header").bounding_box()
        assert height and height["height"] <= 104
    page.screenshot(path=SCREENSHOTS / "entete-visiteur.png")


def test_the_links_of_a_member_stay_on_one_line(page: Page, teacher: User) -> None:
    sign_in(page, teacher)
    page.goto("/espace/profil/")
    assert len({top for top, _, _, _ in read_lines(page)}) == 2
    # The line slides, and the current page is in view.
    current = page.locator(".nav [aria-current]")
    expect(current).to_be_in_viewport(ratio=1)
    page.get_by_role("button", name="Se déconnecter").focus()
    expect(page.get_by_role("button", name="Se déconnecter")).to_be_in_viewport()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=SCREENSHOTS / "entete-membre.png")


def test_every_page_loads_the_font_early(page: Page) -> None:
    asked: list[str] = []
    page.on("request", lambda one: asked.append(one.url) if "outfit" in one.url else None)
    for address in ("/", "/apprendre/", "/entrainement/", "/connexion/", "/inconnu/"):
        asked.clear()
        page.goto(address)
        page.wait_for_function("document.fonts.check('700 16px Outfit')")
        link = page.locator('link[rel="preload"][as="font"]')
        assert link.get_attribute("crossorigin") is not None
        # The same address as in the style sheet, so the file never comes twice.
        assert len(asked) <= 1
