"""Friends without an account create a game and play it, in real browsers."""

from playwright.sync_api import Page, expect

from apps.accounts.models import User
from apps.questions.models import Status
from tests.browser import check_page
from tests.factories import create_references, make_question
from tests.test_e2e_automatic import pages, pytestmark
from tests.test_e2e_live import join, see

__all__ = ["pages", "pytestmark"]


def test_friends_play_without_an_account(pages: list[Page], teacher: User) -> None:
    host, alice, bob = pages
    create_references()
    for number in range(1, 6):
        make_question(
            teacher, status=Status.PUBLISHED, statement=f"Question test {number}", time_limit=30
        )
    host.goto("/")
    host.get_by_role("link", name="Créer une partie").click()
    expect(host.get_by_label("Passer à la suite automatiquement")).to_be_checked()
    expect(host.get_by_label("Nombre d'équipes")).to_be_hidden()
    check_page(host, "partie-sans-compte")
    host.set_viewport_size({"width": 1280, "height": 720})
    host.get_by_role("button", name="Créer la partie").click()
    expect(host.locator(".errorlist")).to_contain_text("Choisis au moins un niveau")
    host.locator('input[name="levels"][value="A1"]').check(force=True)
    host.get_by_role("button", name="Créer la partie").click()
    expect(host.get_by_text("Pour jouer aussi")).to_be_visible()
    check_page(host, "partie-sans-compte-salle")
    host.set_viewport_size({"width": 1280, "height": 720})
    pin = host.locator(".lobby__pin").inner_text()[-7:]
    join(alice, pin, "Alice")
    join(bob, pin, "Bob")
    # The creator plays too, in a second tab of the same browser.
    own = host.context.new_page()
    join(own, pin, "Chloe")
    host.bring_to_front()
    host.reload()
    host.get_by_role("button", name="Commencer").click()
    for number in range(1, 6):
        progress = alice.locator(
            "[data-field=progress]:visible", has_text=f"Question {number} sur 5"
        )
        expect(progress).to_be_visible(timeout=20000)
        for player, choice in ((alice, 1), (bob, 0), (own, 1)):
            expect(player.locator("#choices button").nth(choice)).to_be_enabled(timeout=20000)
            player.locator("#choices button").nth(choice).click()
        see(alice, "Juste")
        see(bob, "Faux")
    expect(host.get_by_role("link", name="Créer une autre partie")).to_be_visible(timeout=30000)
    expect(alice.locator('[data-screen="finished"]')).to_be_visible()
    check_page(host, "partie-sans-compte-fin")
    host.get_by_role("link", name="Créer une autre partie").click()
    expect(host.get_by_role("heading", level=1)).to_have_text("Créer une partie")
