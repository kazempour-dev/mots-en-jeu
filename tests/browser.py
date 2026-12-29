"""Helpers for the browser tests."""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from axe_playwright_python.sync_playwright import Axe
from django.db import connection
from playwright.sync_api import Locator, Page, expect

from apps.accounts.domain import totp
from apps.accounts.models import User
from tests.conftest import PASSWORD

SCREENSHOTS = Path("test-results")
# Readers may change these four values (WCAG 1.4.12).
TEXT_SPACING = """* { line-height: 1.5 !important; letter-spacing: 0.12em !important;
    word-spacing: 0.16em !important } p { margin-bottom: 2em !important }"""
# The Content Security Policy blocks an ordinary <style> element.
APPLY_STYLE = """(css) => {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(css);
    document.adoptedStyleSheets = [sheet];
}"""


def sign_in(page: Page, user: User) -> None:
    page.goto("/connexion/")
    page.get_by_label("Adresse e-mail").fill(user.email)
    page.get_by_label("Mot de passe").fill(PASSWORD)
    page.get_by_role("button", name="Se connecter").click()
    if user.is_admin:
        page.get_by_label("Code").fill(next_code(user))
        page.get_by_role("button", name="Continuer").click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Bonjour")


def next_code(user: User) -> str:
    """A code that this account has not used yet, for tests that sign in twice."""
    user.refresh_from_db()
    if not user.totp_key:
        raise AssertionError("This account has no two-step login.")
    period = max(int(time.time()) // totp.PERIOD - 1, user.totp_last_period + 1)
    return totp.code_at(user.totp_key, period)


def off_the_loop[R](action: Callable[[], R]) -> R:
    """Run a service. Playwright keeps an event loop in this thread, and live messages refuse it."""

    def run() -> R:
        try:
            return action()
        finally:
            connection.close()

    with ThreadPoolExecutor(1) as pool:
        return pool.submit(run).result()


def check_page(page: Page, name: str) -> None:
    # Colours are only final once elements have finished appearing.
    page.evaluate("""Promise.allSettled(document.getAnimations()
        .filter((item) => item.effect.getTiming().iterations !== Infinity)
        .map((item) => item.finished))""")
    # The size of buttons is a WCAG 2.2 rule that axe leaves out by default.
    results = Axe().run(page, options={"rules": {"target-size": {"enabled": True}}})
    assert results.violations_count == 0, results.generate_report()
    _check_dark(page, name)
    _check_width(page, f"{name} at 320 px")
    page.evaluate(APPLY_STYLE, TEXT_SPACING)
    _check_width(page, f"{name} with wide text spacing")
    page.set_viewport_size({"width": 640, "height": 640})
    page.evaluate(APPLY_STYLE, "html { font-size: 200% }")
    _check_width(page, f"{name} with text twice as large")
    page.evaluate(APPLY_STYLE, "")
    page.set_viewport_size({"width": 320, "height": 640})
    SCREENSHOTS.mkdir(exist_ok=True)
    page.screenshot(path=SCREENSHOTS / f"{name}-phone.png", full_page=True)
    page.set_viewport_size({"width": 1280, "height": 800})
    page.screenshot(path=SCREENSHOTS / f"{name}-desktop.png", full_page=True)
    page.set_viewport_size({"width": 320, "height": 640})


def _check_dark(page: Page, name: str) -> None:
    """The same state with the dark colours. The live game keeps its own."""
    if page.locator("body.live").count():
        return
    page.evaluate("document.documentElement.dataset.theme = 'dark'")
    page.wait_for_timeout(150)
    results = Axe().run(page, options={"runOnly": ["color-contrast"]})
    assert results.violations_count == 0, f"{name}, dark: {results.generate_report()}"
    SCREENSHOTS.mkdir(exist_ok=True)
    page.screenshot(path=SCREENSHOTS / f"{name}-sombre.png", full_page=True)
    page.evaluate("document.documentElement.dataset.theme = 'light'")
    page.wait_for_timeout(150)


def reach_with_keyboard(page: Page, target: Locator) -> None:
    """Press Tab until the element has the focus, then check that the focus can be seen."""
    for _ in range(60):
        page.keyboard.press("Tab")
        if target.evaluate("(element) => element === document.activeElement"):
            outline = target.evaluate("(element) => getComputedStyle(element).outlineStyle")
            assert outline != "none", f"The focus is invisible on {target}"
            return
    raise AssertionError(f"The keyboard cannot reach {target}")


def _check_width(page: Page, description: str) -> None:
    overflow = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    assert overflow <= 0, f"{description}: the page scrolls sideways by {overflow} px"
