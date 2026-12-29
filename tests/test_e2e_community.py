"""The community in real browsers, from the registration to the decision of an administrator."""

import re
from collections.abc import Iterator

import pytest
from django.core import mail
from playwright.sync_api import Browser, Page, expect

from apps.accounts.forms import RegistrationForm
from apps.accounts.models import User
from apps.community.models import Item
from apps.community.services import moderation, writing
from apps.core.selectors import get_site_settings
from tests.browser import check_page, off_the_loop, sign_in
from tests.conftest import PASSWORD
from tests.factories import create_references, make_quiz
from tests.test_community import member, write

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture(autouse=True)
def references(transactional_db: None) -> None:
    create_references()


@pytest.fixture
def pages(browser: Browser, live_site: str) -> Iterator[list[Page]]:
    contexts = [
        browser.new_context(base_url=live_site, viewport={"width": 320, "height": 640})
        for _ in range(2)
    ]
    problems: list[str] = []
    for context in contexts:
        context.on("weberror", lambda error: problems.append(str(error.error)))
    yield [context.new_page() for context in contexts]
    for context in contexts:
        context.close()
    assert problems == []


def test_new_member_publishes(pages: list[Page], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(RegistrationForm, "MIN_SECONDS", 0)
    site = get_site_settings()
    site.registration_is_open = True
    site.save()
    page = pages[0]
    page.goto("/connexion/")
    page.get_by_role("main").get_by_role("link", name="Créer un compte").click()
    expect(page.get_by_label("Laissez ce champ vide")).not_to_be_in_viewport()
    check_page(page, "communaute-inscription")
    page.get_by_label("Nom public").fill("Nouvelle Plume")
    page.get_by_label("Adresse e-mail").fill("plume@example.test")
    page.get_by_label("Mot de passe", exact=True).fill(PASSWORD)
    page.get_by_label("Confirmez le mot de passe").fill(PASSWORD)
    page.get_by_label("16 ans ou plus").check()
    page.get_by_label("J'ai lu les règles").check()
    page.wait_for_timeout(1100)
    page.get_by_role("button", name="Créer mon compte").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Regardez vos e-mails")
    check_page(page, "communaute-inscription-envoyee")
    for _ in range(50):
        if mail.outbox:
            break
        page.wait_for_timeout(100)
    link = re.search(r"/inscription/\S+", str(mail.outbox[0].body))
    assert link
    page.goto(link[0])
    check_page(page, "communaute-confirmation")
    page.get_by_label("Votre mot de passe").fill(PASSWORD)
    page.get_by_role("button", name="Confirmer mon compte").click()
    expect(page.get_by_text("Bienvenue, Nouvelle Plume")).to_be_visible()
    page.get_by_role("link", name="Plus tard").click()
    page.get_by_role("navigation").get_by_role("link", name="Communauté").click()

    page.get_by_role("link", name="Contribuer").click()
    check_page(page, "communaute-contribuer")
    page.get_by_role("link", name="Choix multiple").click()
    page.get_by_label("Niveau").select_option("A1")
    page.get_by_label("Thème").select_option("Articles")
    page.get_by_label("Énoncé").fill("Complète : ___ soleil brille.")
    page.get_by_label("Choix 1").fill("Le")
    page.get_by_label("Choix 2").fill("La")
    page.get_by_label("Bonne réponse").select_option("Choix 1")
    expect(page.locator("#phone")).to_contain_text("soleil brille")
    check_page(page, "communaute-formulaire")
    page.get_by_label("Ce contenu est de moi").check()
    page.get_by_role("button", name="Publier").click()
    expect(page.get_by_text("Communauté – non vérifiée").first).to_be_visible()
    check_page(page, "communaute-question")
    page.get_by_role("link", name="Essayer").click()
    check_page(page, "communaute-essai")
    page.get_by_role("button", name="Le", exact=False).first.click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Juste")
    check_page(page, "communaute-essai-juste")


def test_corrections_history_and_moderation(
    pages: list[Page], admin_user: User, teacher: User
) -> None:
    author, first, second, reader = off_the_loop(
        lambda: [member(name) for name in ("Autrice", "Bilal", "Chen", "Dana")]
    )
    item: Item = off_the_loop(
        lambda: writing.publish(write("Une question a relire"), author=author)
    )
    page, office = pages
    sign_in(page, first)
    page.goto(f"/communaute/{item.pk}/")
    page.get_by_role("link", name="Proposer une correction").click()
    expect(page.get_by_text("Votre correction sera appliquée")).to_be_visible()
    page.get_by_label("Énoncé").fill("Une question à relire")
    page.get_by_label("Raison du changement").fill("Il manque un accent.")
    page.get_by_label("Ce contenu est de moi").check()
    page.get_by_role("button", name="Proposer", exact=True).click()
    expect(page.locator("ins").first).to_have_text("à")
    page.get_by_label("Votre commentaire").fill("Merci pour cette question.")
    page.get_by_role("button", name="Publier le commentaire").click()
    expect(page.get_by_text("Merci pour cette question.")).to_be_visible()
    check_page(page, "communaute-correction")
    proposal = item.proposals.get()
    for voter in (second, reader):
        off_the_loop(lambda voter=voter: writing.vote(proposal.pk, by=voter))  # type: ignore[misc]
    page.goto(f"/communaute/{item.pk}/historique/")
    expect(page.get_by_text("par les votes")).to_be_visible()
    check_page(page, "communaute-historique")
    page.goto("/communaute/entrainement/")
    check_page(page, "communaute-entrainement")

    page.goto(f"/communaute/{item.pk}/signaler/")
    check_page(page, "communaute-signalement")
    page.get_by_label("Motif").select_option("Haine ou insulte")
    page.get_by_role("button", name="Signaler").click()
    off_the_loop(
        lambda: moderation.report_serious(item, reason="hate", text="Pour le test", by=second)
    )
    page.goto(f"/communaute/{item.pk}/")
    expect(page.get_by_role("heading", level=1)).to_contain_text("introuvable")

    sign_in(office, admin_user)
    office.goto("/communaute/moderation/")
    check_page(office, "communaute-moderation")
    office.get_by_role("button", name="Rendre visible").click()
    page.goto("/communaute/")
    expect(page.get_by_role("link", name="Une question à relire")).to_be_visible()
    check_page(page, "communaute-liste")
    office.goto("/administration/reglages/communaute/")
    check_page(office, "communaute-reglages")


def test_teacher_uses_a_community_question(pages: list[Page], teacher: User) -> None:
    author = off_the_loop(lambda: member("Autrice"))
    item: Item = off_the_loop(lambda: writing.publish(write("Une question utile"), author=author))
    off_the_loop(lambda: make_quiz(teacher))
    page = pages[0]
    sign_in(page, teacher)
    page.goto(f"/communaute/{item.pk}/")
    page.get_by_label("Quiz", exact=True).select_option("Quiz test")
    check_page(page, "communaute-ajout-quiz")
    page.get_by_role("button", name="Ajouter").click()
    expect(page.get_by_text("La question est dans")).to_be_visible()
    page.get_by_role("link", name="Rejoignez la communauté").click()
    check_page(page, "communaute-adhesion")
    page.goto("/communaute/regles/")
    check_page(page, "communaute-regles")
    page.goto("/confidentialite/")
    check_page(page, "communaute-confidentialite")
