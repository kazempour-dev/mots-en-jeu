"""A member without any training: cards, a real game with three players, general results."""

from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, expect

from apps.accounts.models import Role, User
from apps.core.models import SiteSettings
from apps.core.selectors import get_site_settings
from apps.questions.models import Status
from tests.browser import check_page, sign_in
from tests.conftest import create_account
from tests.factories import create_references, make_question
from tests.test_e2e_live import join

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]
NAMES = ("Alice", "Bob", "Chloé")


@pytest.fixture
def contexts(browser: Browser, live_site: str) -> Iterator[list[BrowserContext]]:
    contexts = [
        browser.new_context(base_url=live_site, viewport={"width": 320, "height": 640})
        for _ in range(5)
    ]
    problems: list[str] = []
    for context in contexts:
        context.on("weberror", lambda error: problems.append(str(error.error)))
    yield contexts
    for context in contexts:
        context.close()
    assert problems == []


@pytest.fixture
def people(transactional_db: None) -> tuple[User, User]:
    create_references()
    owner = create_account(Role.OWNER, two_steps=True)
    for number in (1, 2, 3):
        make_question(owner, status=Status.PUBLISHED, statement=f"Enonce officiel {number}")
    SiteSettings.objects.filter(pk=get_site_settings().pk).update(registration_is_open=True)
    return create_account(Role.CONTRIBUTOR), owner


def play(host: Page, players: list[Page]) -> None:
    host.get_by_role("button", name="Commencer").click()
    for number in range(3):
        for page in players:
            question = page.locator('[data-screen="question"]')
            expect(question).to_be_visible(timeout=20000)
            question.locator("#choices button").nth(number % 2).click()
        forward = host.locator('[data-command="game.next"]:visible')
        expect(forward).to_be_visible(timeout=20000)
        forward.click()
        expect(host.locator('[data-screen="LEADERBOARD"]')).to_be_visible()
        forward.click()
    expect(host.locator('[data-screen="FINISHED"]')).to_be_visible(timeout=15000)


def test_a_member_hosts_a_game(contexts: list[BrowserContext], people: tuple[User, User]) -> None:
    member, owner = people
    host, admin, *players = (context.new_page() for context in contexts)
    sign_in(host, member)
    check_page(host, "membre-espace")
    host.get_by_role("link", name="Créer ma première partie").first.click()
    check_page(host, "membre-premiere-partie")
    host.goto("/aide/")
    check_page(host, "membre-aide")

    host.goto("/quiz/nouveau/")
    host.get_by_role("checkbox", name="A1 Je débute").check()
    host.get_by_role("checkbox", name="Articles").check()
    host.get_by_role("button", name="Créer le quiz").click()
    expect(host.locator(".draft > li")).to_have_count(3)
    expect(host.get_by_text("Enonce officiel")).to_have_count(0)
    check_page(host, "membre-brouillon")
    host.get_by_label("Titre").fill("Quiz entre amis")
    host.locator(".go button").click()
    check_page(host, "membre-quiz")
    host.get_by_role("link", name="Jouer").click()
    expect(host.get_by_text("Évaluation")).to_have_count(0)
    host.get_by_role("button", name="Lancer la partie").click()
    pin = host.locator(".lobby__pin").inner_text()[-7:]
    for page, name in zip(players, NAMES, strict=True):
        join(page, pin, name)

    # One player reports the game in another tab, and stays in it.
    with contexts[2].expect_page() as opened:
        players[0].get_by_role("link", name="Signaler cette partie").click()
    report = opened.value
    check_page(report, "signaler-partie")
    report.get_by_role("radio").first.check()
    report.get_by_role("button", name="Envoyer").click()
    expect(report.get_by_role("heading", name="Merci, c'est envoyé")).to_be_visible()
    report.close()
    sign_in(admin, owner)
    admin.goto("/administration/parties/")
    expect(admin.get_by_text("Quiz entre amis").first).to_be_visible()
    check_page(admin, "surveillance")

    play(host, players)
    host.get_by_role("link", name="Voir les résultats").click()
    expect(host.get_by_role("heading", name="Thèmes à revoir")).to_be_visible()
    check_page(host, "membre-resultats")
    expect(host.get_by_text("Alice")).to_have_count(0)
    expect(host.get_by_text("Enonce officiel")).to_have_count(0)

    # The same person teaches.
    host.goto("/espace/")
    host.get_by_role("link", name="Je suis enseignant").click()
    check_page(host, "demande-enseignant")
    host.get_by_label("Nom de votre école").fill("École Test, Genève")
    host.get_by_role("button", name="Envoyer").click()
    expect(host.get_by_text("Votre demande est envoyée").first).to_be_visible()
    admin.goto("/administration/utilisateurs/")
    check_page(admin, "demandes")
    admin.get_by_role("button", name="Accepter").click()
    host.goto("/espace/")
    expect(host.get_by_role("link", name="Classes").first).to_be_visible()
