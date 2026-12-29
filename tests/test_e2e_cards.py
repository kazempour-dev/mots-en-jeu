"""Choosing with the cards in a real browser: free practice, and an automatic quiz played live."""

import re
from typing import Any

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, expect

from apps.accounts.models import User
from apps.questions.domain.drafts import Kind
from apps.questions.models import Question, Status, Topic
from apps.quizzes.models import Quiz
from tests.browser import check_page, reach_with_keyboard, sign_in
from tests.factories import create_references, make_question
from tests.test_e2e_live import contexts, join, see

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]
__all__ = ["contexts"]

PLACES = (
    ("A1", "Articles"),
    ("A1", "Nourriture"),
    ("A2", "Santé"),
    ("B1", "Subjonctif"),
    ("B2", "Médias"),
    ("C1", "Travail"),
)


@pytest.fixture
def bank(transactional_db: None, teacher: User) -> None:
    """Four questions for each topic: three with choices, one to write."""
    create_references()
    for level, name in PLACES:
        topic = Topic.objects.get_or_create(name=name)[0]
        for number in range(1, 5):
            changes: dict[str, Any] = {}
            if number == 4:
                changes = {"kind": Kind.TEXTE, "choices": (), "correct_choice": None}
                changes["answers"] = ("test",)
            question = make_question(
                teacher,
                status=Status.PUBLISHED,
                statement=f"Question test {number}, {name}",
                time_limit=60,
                **changes,
            )
            question.topic, question.level = topic, level
            question.save()


def answer(page: Page) -> None:
    if page.get_by_label("Ta réponse").is_visible():
        page.get_by_label("Ta réponse").fill("test")
        page.get_by_role("button", name=re.compile("^(Vérifier|Envoyer)$")).click()
    else:
        page.get_by_role("button", name="Choix B").click()


@pytest.mark.parametrize("has_script", [True, False])
def test_practice_from_the_cards_to_the_result(
    browser: Browser, live_site: str, bank: None, has_script: bool
) -> None:
    """Three topics from start to end. The choice also works without JavaScript."""
    context = browser.new_context(
        base_url=live_site, viewport={"width": 390, "height": 700}, java_script_enabled=has_script
    )
    page = context.new_page()
    for level, name in PLACES[1:]:
        page.goto("/entrainement/")
        page.get_by_role("link", name=level).click()
        expect(page.get_by_role("radio", name="Tous les thèmes")).to_be_checked()
        # The browser remembers the last number, here the four questions of the topic before.
        number = page.get_by_label("Nombre de questions", exact=True)
        if has_script and name != PLACES[1][1]:
            expect(number).to_have_value("4")
        page.get_by_role("radio", name=name).check()
        page.get_by_label("Nombre de questions", exact=True).fill("5")
        start = page.get_by_role("button", name="Commencer")
        # Visible without scrolling, wherever the pupil is on the page.
        expect(start).to_be_in_viewport()
        start.click()
        expect(page.get_by_text("Question 1 sur 4")).to_be_visible()
        if not has_script:
            continue
        for _ in range(4):
            expect(page.get_by_text(f", {name}")).to_be_visible()
            answer(page)
            see(page, "Juste")
            page.get_by_role("button", name=re.compile("Question suivante|Voir le bilan")).click()
        see(page, "Bilan de ton entraînement")
    context.close()


def test_cards_with_the_keyboard(browser: Browser, live_site: str, bank: None) -> None:
    context = browser.new_context(base_url=live_site, viewport={"width": 1280, "height": 800})
    page = context.new_page()
    page.goto("/entrainement/")
    page.get_by_role("link", name="A1").focus()
    page.keyboard.press("Enter")
    reach = page.get_by_role("radio", name="Tous les thèmes")
    for _ in range(30):
        page.keyboard.press("Tab")
        if reach.evaluate("(element) => element === document.activeElement"):
            break
    body = reach.locator("xpath=following-sibling::span")
    assert body.evaluate("(element) => getComputedStyle(element).outlineStyle") == "solid"
    page.keyboard.press("ArrowDown")
    expect(page.get_by_role("radio", name="Nourriture")).to_be_checked()
    reach_with_keyboard(page, page.get_by_role("button", name="Commencer"))
    page.keyboard.press("Enter")
    expect(page.get_by_text("Question 1 sur 4")).to_be_visible()
    context.close()


def test_automatic_quiz_is_checked_then_played(
    contexts: list[BrowserContext], teacher: User, bank: None
) -> None:
    host, alice, bob = (context.new_page() for context in contexts[:3])
    sign_in(host, teacher)
    host.goto("/quiz/")
    host.get_by_role("link", name="Nouveau quiz").click()
    host.get_by_role("button", name="Créer le quiz").click()
    expect(host.get_by_role("alert")).to_contain_text("Choisissez au moins un niveau ou un thème.")
    check_page(host, "quiz-cartes")

    # The topics follow the levels.
    host.get_by_role("checkbox", name="A1 Je débute").check()
    host.get_by_role("checkbox", name="A2 Je me débrouille").check()
    expect(host.get_by_role("checkbox", name="Subjonctif")).to_be_hidden()
    everything = host.get_by_role("checkbox", name="Tous les thèmes")
    expect(everything).to_be_checked()
    for name in ("Nourriture", "Santé"):
        host.get_by_role("checkbox", name=name).check()
    expect(everything).not_to_be_checked()
    host.get_by_label("Nombre de questions", exact=True).fill("5")
    host.get_by_role("button", name="Créer le quiz").click()

    see(host, "Vérifier le quiz")
    expect(host.get_by_label("Titre")).to_have_value("A1 et A2 – Nourriture, Santé")
    questions = host.locator(".draft > li")
    expect(questions).to_have_count(5)
    check_page(host, "quiz-verifier")
    first = questions.first.locator(".question__statement").inner_text()
    host.get_by_role("button", name="Remplacer la question 1", exact=True).click()
    expect(questions.first).not_to_contain_text(first)
    second = questions.nth(1).locator(".question__statement").inner_text()
    host.get_by_role("button", name="Monter la question 2").click()
    expect(questions.first).to_contain_text(second)
    for left in (4, 3):
        host.get_by_role("button", name=f"Retirer la question {left + 1}").click()
        expect(questions).to_have_count(left)
    order = [
        item.locator(".question__statement").inner_text().replace("\N{NO-BREAK SPACE}", " ")
        for item in questions.all()
    ]
    assert not Quiz.objects.exists()
    # The Enter key in the title saves, and does not replace a question.
    host.get_by_label("Titre").fill("Quiz test")
    host.get_by_label("Titre").press("Enter")
    expect(host.get_by_text("Le quiz est enregistré.")).to_be_visible()
    items = Quiz.objects.get().items.order_by("position")
    assert [item.question.statement for item in items] == order

    # A complete live game with this quiz.
    host.get_by_role("link", name="Jouer").click()
    host.get_by_role("button", name="Lancer la partie").click()
    pin = host.locator(".lobby__pin").inner_text()[-7:]
    for page, nickname in ((alice, "Alice"), (bob, "Bob")):
        join(page, pin, nickname)
    host.get_by_role("button", name="Commencer").click()
    for number, statement in enumerate(order, start=1):
        for page in (alice, bob):
            see(page, statement)
            answer(page)
        see(alice, "Juste")
        see(bob, "Juste")
        host.get_by_role("button", name="Voir le classement").click()
        name = "Question suivante" if number < len(order) else "Voir le podium"
        host.get_by_role("button", name=name).click()
    see(host, "Bravo à toutes et à tous !")
    see(alice, "Partie terminée")
    host.get_by_role("link", name="Voir le rapport").click()
    expect(host.get_by_role("rowheader", name="Alice")).to_be_visible()


def test_cards_do_not_move_the_page(browser: Browser, live_site: str, bank: None) -> None:
    """Pictures keep their place while they load, and nothing moves for who asked for calm."""
    context = browser.new_context(
        base_url=live_site, viewport={"width": 390, "height": 700}, reduced_motion="reduce"
    )
    page = context.new_page()
    page.add_init_script("""window.shift = 0; new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) window.shift += entry.value;
    }).observe({ type: "layout-shift", buffered: true });""")
    page.goto("/entrainement/?niveau=A1")
    page.wait_for_load_state("networkidle")
    page.mouse.wheel(0, 2000)
    page.wait_for_timeout(500)
    assert page.evaluate("window.shift") < 0.02
    assert page.evaluate("document.getAnimations().length") == 0
    sizes = page.evaluate("""performance.getEntriesByType("resource")
        .filter((item) => item.name.includes("/cartes/")).map((item) => item.decodedBodySize)""")
    assert sizes and max(sizes) <= 25 * 1024
    assert Question.objects.count() == 24
    context.close()
