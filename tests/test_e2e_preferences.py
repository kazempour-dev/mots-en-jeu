"""What the browser remembers: « Oui », « Non », erase, 90 days, and a blocked storage."""

import json
import re
from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, expect

from apps.accounts.models import User
from apps.questions.models import Status, Topic
from tests.browser import check_page
from tests.factories import create_references, make_question

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]
BLOCKED = """Object.defineProperty(window, "localStorage", {
    get() { throw new DOMException("blocked", "SecurityError"); }
});"""
QUESTION = "Garder mes progrès sur cet appareil ?"


@pytest.fixture
def context(browser: Browser, live_site: str) -> Iterator[BrowserContext]:
    context = browser.new_context(base_url=live_site, viewport={"width": 320, "height": 640})
    problems: list[str] = []
    context.on("weberror", lambda error: problems.append(str(error.error)))
    yield context
    context.close()
    assert problems == []


@pytest.fixture
def bank(transactional_db: None, teacher: User) -> None:
    create_references()
    other, _ = Topic.objects.get_or_create(name="Nourriture")
    for topic in (Topic.objects.get(name="Articles"), other):
        for _ in range(5):
            make_question(teacher, status=Status.PUBLISHED, topic=topic)


def practise(page: Page, topic: str, choice: str) -> None:
    page.goto("/entrainement/?niveau=A1")
    page.get_by_role("radio", name=topic).check()
    page.get_by_label("Nombre de questions", exact=True).fill("5")
    page.get_by_role("button", name="Commencer").click()
    for _ in range(5):
        page.get_by_role("button", name=choice).click()
        page.get_by_role("button", name=re.compile("Question suivante|Voir le bilan")).click()
    expect(page.get_by_role("heading", name="Bilan de ton entraînement")).to_be_visible()


def stored(page: Page) -> dict[str, str]:
    found: dict[str, str] = page.evaluate("({ ...localStorage })")
    return found


def test_yes_helps_then_everything_is_erased(context: BrowserContext, bank: None) -> None:
    page = context.new_page()
    page.goto("/entrainement/")
    expect(page.get_by_role("heading", name="Pour toi")).to_be_hidden()
    assert stored(page) == {}
    practise(page, "Articles", "Choix A")
    # Nothing about the results before « Oui ».
    assert "mej-progres" not in stored(page)
    expect(page.get_by_role("heading", name=QUESTION)).to_be_visible()
    check_page(page, "bilan-question")
    page.get_by_role("button", name="Oui", exact=True).click()
    expect(page.get_by_text("Tes progrès restent sur cet appareil.")).to_be_visible()
    page.reload()
    expect(page.get_by_role("heading", name=QUESTION)).to_be_hidden()
    saved = json.loads(stored(page)["mej-progres"])
    (topic,) = saved["topics"].values()
    # Reloading the page counts nothing twice, and no answer is kept.
    assert [(run["right"], run["wrong"]) for run in topic["runs"]] == [(0, 5)]
    assert "Choix" not in json.dumps(saved)

    practise(page, "Nourriture", "Choix A")
    page.goto("/entrainement/")
    expect(page.get_by_role("heading", name="Pour toi")).to_be_visible()
    expect(page.get_by_text("Tu as eu 5 erreurs dans ce thème.")).to_have_count(2)
    check_page(page, "pour-toi")
    page.get_by_role("link", name="Reprendre : A1 · Nourriture").click()
    expect(page.get_by_role("radio", name="Nourriture")).to_be_checked()
    expect(page.get_by_label("Nombre de questions", exact=True)).to_have_value("5")
    page.goto("/entrainement/")
    page.get_by_role("button", name="Un mélange pour toi").click()
    expect(page.get_by_text("Question 1 sur 10")).to_be_visible()

    page.goto("/")
    page.get_by_role("link", name="Mes préférences").click()
    expect(page.get_by_role("row", name="A1 · Articles")).to_contain_text("5")
    check_page(page, "preferences")
    page.get_by_role("button", name="Tout effacer sur cet appareil").click()
    expect(page.get_by_text("Tout est effacé sur cet appareil.")).to_be_visible()
    assert stored(page) == {}


def test_no_is_respected(context: BrowserContext, bank: None) -> None:
    page = context.new_page()
    practise(page, "Articles", "Choix A")
    page.get_by_role("button", name="Non", exact=True).click()
    expect(page.get_by_text("D'accord, rien n'est gardé.")).to_be_visible()
    practise(page, "Articles", "Choix A")
    expect(page.get_by_role("heading", name=QUESTION)).to_be_hidden()
    assert json.loads(stored(page)["mej-progres"]) == {"answer": "non", "last": "", "topics": {}}
    page.goto("/entrainement/")
    expect(page.get_by_text("Tu as eu")).to_have_count(0)
    # The last choice is another setting, with its own switch.
    page.goto("/preferences/")
    page.get_by_role("checkbox", name="Retenir mon niveau").uncheck()
    practise(page, "Articles", "Choix B")
    assert json.loads(stored(page)["mej-choix"]) == {"off": True}


def test_everything_disappears_after_ninety_days(context: BrowserContext, bank: None) -> None:
    page = context.new_page()
    page.goto("/")
    page.evaluate("""() => {
        localStorage.setItem("mej-visite", '"2020-01-01"');
        localStorage.setItem("mej-choix", '{"level":"A1"}');
        localStorage.setItem("sound-muted", "yes");
    }""")
    page.goto("/entrainement/")
    assert stored(page) == {}


def test_the_site_works_with_a_blocked_storage(context: BrowserContext, bank: None) -> None:
    context.add_init_script(BLOCKED)
    page = context.new_page()
    practise(page, "Articles", "Choix B")
    expect(page.get_by_role("heading", name=QUESTION)).to_be_hidden()
    page.goto("/entrainement/")
    expect(page.get_by_role("heading", name="Pour toi")).to_be_hidden()
    page.goto("/preferences/")
    expect(page.get_by_text("Ton navigateur bloque la mémoire du site")).to_be_visible()


def test_a_lesson_leads_to_its_practice(context: BrowserContext, bank: None) -> None:
    page = context.new_page()
    page.goto("/")
    page.get_by_role("link", name="Lire une leçon courte").click()
    check_page(page, "lecons")
    page.get_by_role("link", name="A1 · Je débute").click()
    check_page(page, "lecons-niveau")
    page.get_by_role("link", name="Articles").click()
    page.get_by_text("Voir la réponse 1").click()
    expect(page.get_by_text("On parle d'une quantité qu'on ne compte pas.")).to_be_visible()
    check_page(page, "lecon")
    page.get_by_role("link", name="S'entraîner : Articles").click()
    expect(page.get_by_role("radio", name="Articles")).to_be_checked()


def test_any_number_of_questions(context: BrowserContext, bank: None) -> None:
    page = context.new_page()
    page.goto("/entrainement/?niveau=A1")
    number = page.get_by_label("Nombre de questions", exact=True)
    expect(number).to_have_value("10")
    expect(page.get_by_text("10 questions disponibles, environ 3 minutes")).to_be_visible()
    check_page(page, "nombre-de-questions")
    page.get_by_role("button", name="Une question de moins").click()
    expect(number).to_have_value("9")
    page.get_by_role("button", name="Une question de plus").click()
    expect(number).to_have_value("10")
    slider = page.get_by_label("Nombre de questions, avec un curseur")
    slider.focus()
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowLeft")
    expect(number).to_have_value("8")

    # A topic with fewer questions lowers the number and says so. The wish comes back.
    page.get_by_role("radio", name="Articles").check()
    expect(number).to_have_value("5")
    expect(page.get_by_text("Nombre réduit à 5")).to_be_visible()
    page.get_by_role("radio", name="Tous les thèmes").check()
    expect(number).to_have_value("8")
    expect(page.get_by_text("Nombre réduit")).to_have_count(0)
    # Typed: too large, empty, then right.
    number.fill("500")
    number.press("Tab")
    expect(number).to_have_value("10")
    expect(page.get_by_text("Nombre réduit à 10")).to_be_visible()
    number.fill("")
    number.press("Tab")
    expect(number).to_have_value("1")
    number.fill("7")
    page.get_by_role("button", name="Commencer").click()
    expect(page.get_by_text("Question 1 sur 7")).to_be_visible()

    page.get_by_role("button", name="Choix B").click()
    check_page(page, "terminer-maintenant")
    page.get_by_role("button", name="Terminer maintenant").click()
    expect(page.get_by_role("heading", name="Bilan de ton entraînement")).to_be_visible()
    expect(page.get_by_text("Tu as tout réussi")).to_be_visible()


def test_the_number_without_javascript(browser: Browser, live_site: str, bank: None) -> None:
    context = browser.new_context(base_url=live_site, java_script_enabled=False)
    page = context.new_page()
    page.goto("/entrainement/?niveau=A1")
    expect(page.get_by_role("button", name="Une question de plus")).to_have_count(0)
    page.get_by_label("Nombre de questions", exact=True).fill("0")
    page.get_by_role("button", name="Commencer").click()
    expect(page.get_by_text("Le nombre de questions doit être")).to_be_visible()
    page.get_by_label("Nombre de questions", exact=True).fill("3")
    page.get_by_role("button", name="Commencer").click()
    expect(page.get_by_text("Question 1 sur 3")).to_be_visible()
    context.close()


def test_light_dark_and_automatic(browser: Browser, live_site: str, bank: None) -> None:
    context = browser.new_context(base_url=live_site, color_scheme="light")
    page = context.new_page()
    theme = "document.documentElement.dataset.theme"
    page.goto("/connexion/")
    assert page.evaluate(theme) == "light"
    page.locator(".theme-menu summary").click()
    page.get_by_role("radio", name="Sombre").check()
    assert page.evaluate(theme) == "dark"
    page.keyboard.press("Escape")
    expect(page.get_by_role("radio", name="Sombre")).to_be_hidden()
    assert stored(page)["mej-apparence"] == '"sombre"'

    # The next page is dark from its first drawing: the script stands before the body.
    page.add_init_script("""addEventListener("DOMContentLoaded", () => {
        window.first = getComputedStyle(document.body).backgroundColor; });""")
    page.goto("/entrainement/")
    assert page.evaluate("window.first") == "rgb(10, 35, 41)"
    # Paper stays light.
    page.emulate_media(media="print")
    assert page.evaluate("getComputedStyle(document.body).color") == "rgb(31, 27, 46)"
    page.emulate_media(media="screen")

    page.goto("/preferences/")
    page.locator("#preferences").get_by_role("radio", name="Automatique").check()
    assert "mej-apparence" not in stored(page)
    assert page.evaluate(theme) == "light"
    page.emulate_media(color_scheme="dark")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.goto("/adresse-inconnue/")
    assert page.evaluate(theme) == "dark"
    context.close()
