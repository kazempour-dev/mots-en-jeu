"""The installed application in real browsers, with the versioned files of production."""

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from django.core.management import call_command
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, expect
from pytest_django import Settings

from apps.accounts.models import User
from apps.core.app import write_worker
from apps.core.models import SiteSettings
from tests.browser import check_page, off_the_loop

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]
KEPT = """async () => {
  const all = [];
  for (const name of await caches.keys()) {
    for (const request of await (await caches.open(name)).keys()) all.push(request.url);
  }
  return all;
}"""
READY = "async () => { await navigator.serviceWorker.ready; }"
OFFER = """(answer) => {
  const event = new Event("beforeinstallprompt", { cancelable: true });
  event.prompt = () => { document.documentElement.dataset.asked = "yes"; };
  event.userChoice = Promise.resolve({ outcome: answer });
  window.dispatchEvent(event);
}"""


@pytest.fixture
def versioned_site(settings: Settings, tmp_path: Path, request: pytest.FixtureRequest) -> str:
    """Only versioned files may be kept, and only production gives them a version."""
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "config.storage.StaticStorage"},
    }
    settings.STATIC_ROOT = tmp_path
    call_command("collectstatic", interactive=False, verbosity=0)
    settings.STATICFILES_DIRS = [tmp_path]
    address: str = request.getfixturevalue("live_site")
    return address


@pytest.fixture(params=["chromium", "webkit"])
def context(
    request: pytest.FixtureRequest, browser: Browser, webkit: Browser, versioned_site: str
) -> Iterator[BrowserContext]:
    engine = browser if request.param == "chromium" else webkit
    context = engine.new_context(base_url=versioned_site, viewport={"width": 320, "height": 640})
    yield context
    context.close()


def open_with_worker(context: BrowserContext) -> Page:
    page = context.new_page()
    page.goto("/")
    page.evaluate(READY)
    # The first page came before the service worker.
    page.reload()
    return page


def test_only_versioned_files_are_kept(
    context: BrowserContext, versioned_site: str, teacher: User
) -> None:
    page = open_with_worker(context)
    for address in ("/entrainement/", "/rejoindre/", "/connexion/", "/confidentialite/"):
        page.goto(address)
        expect(page.locator("h1")).to_be_visible()
    kept = [url.removeprefix(versioned_site) for url in page.evaluate(KEPT)]
    assert len(kept) > 8
    assert kept.count("/hors-connexion/") == 1
    for url in kept:
        assert url == "/hors-connexion/" or re.fullmatch(
            r"/static/(css|js|fonts|img/icons|img/reactions)/.+\.[0-9a-f]{12}\.\w+", url
        )


def test_without_a_connection_a_page_says_so(browser: Browser, versioned_site: str) -> None:
    context = browser.new_context(base_url=versioned_site, viewport={"width": 320, "height": 640})
    page = open_with_worker(context)
    context.set_offline(True)
    page.goto("/entrainement/")
    expect(page.get_by_role("heading", name="Pas de connexion à Internet")).to_be_visible()
    # Its style and its font come from the memory of the application.
    assert page.evaluate("getComputedStyle(document.body).fontFamily").startswith("Outfit")
    check_page(page, "hors-connexion")
    context.set_offline(False)
    page.get_by_role("link", name="Réessayer").click()
    expect(page).to_have_url(re.compile("/entrainement/$"))
    expect(page.get_by_role("heading", name="Pas de connexion à Internet")).to_be_hidden()
    context.close()


def test_a_new_version_replaces_the_old_one_without_a_reload(
    context: BrowserContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = open_with_worker(context)
    old = page.evaluate("caches.keys()")
    newer = write_worker().replace('NAME = "mej-app-', 'NAME = "mej-app-new')
    monkeypatch.setattr("apps.core.views.write_worker", lambda: newer)
    page.evaluate("document.documentElement.dataset.same = 'yes'")
    page.evaluate("async () => { await (await navigator.serviceWorker.ready).update(); }")
    for _ in range(50):
        names = page.evaluate("caches.keys()")
        if names != old and len(names) == 1:
            break
        page.wait_for_timeout(100)
    assert len(names) == 1
    assert names[0].startswith("mej-app-new")
    assert page.evaluate("document.documentElement.dataset.same") == "yes"


def test_switched_off_it_leaves_every_device(context: BrowserContext) -> None:
    page = open_with_worker(context)
    assert page.evaluate("caches.keys()")
    off_the_loop(lambda: SiteSettings.objects.update_or_create(pk=1, defaults={"app_is_on": False}))
    page.goto("/rejoindre/")
    for _ in range(50):
        left = page.evaluate(
            "async () => (await navigator.serviceWorker.getRegistrations()).length"
            " + (await caches.keys()).length"
        )
        if not left:
            break
        page.wait_for_timeout(100)
    assert left == 0
    page.goto("/entrainement/")
    expect(page.locator("h1")).to_be_visible()


def test_a_refusal_is_remembered(browser: Browser, versioned_site: str) -> None:
    context = browser.new_context(base_url=versioned_site)
    page = context.new_page()
    page.goto("/")
    link = page.get_by_role("link", name="Installer l'application")
    expect(link).to_be_hidden()
    page.evaluate(OFFER, "dismissed")
    expect(link).to_be_visible()
    link.click()
    expect(page.locator("html")).to_have_attribute("data-asked", "yes")
    expect(link).to_be_hidden()
    page.reload()
    page.evaluate(OFFER, "dismissed")
    expect(link).to_be_hidden()
    context.close()


def test_the_guide_on_an_iphone(
    playwright: Playwright, webkit: Browser, versioned_site: str
) -> None:
    device = playwright.devices["iPhone 14"]
    context = webkit.new_context(**{**device, "base_url": versioned_site})
    page = context.new_page()
    page.goto("/")
    page.get_by_role("link", name="Installer l'application").click()
    expect(page.get_by_text("Sur l'écran d'accueil", exact=True)).to_be_visible()
    check_page(page, "installer-iphone")
    page.get_by_role("button", name="Ne plus me le proposer").click()
    expect(page.get_by_text("le site ne le propose plus")).to_be_visible()
    page.goto("/")
    expect(page.locator(".site-footer")).to_be_visible()
    expect(page.get_by_role("link", name="Installer l'application")).to_be_hidden()
    context.close()
