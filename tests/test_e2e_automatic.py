"""A game that goes on by itself, in real browsers: the teacher only starts it."""

from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, Page, expect

from apps.accounts.models import User
from apps.questions.models import Status
from tests.browser import check_page, sign_in
from tests.factories import create_references, make_question, make_quiz
from tests.test_e2e_live import join, see

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture(params=["chromium", "webkit"])
def pages(request: pytest.FixtureRequest, live_site: str) -> Iterator[list[Page]]:
    engine: Browser = request.getfixturevalue(
        "browser" if request.param == "chromium" else "webkit"
    )
    sizes = [(1280, 720), (390, 780), (390, 780)]
    contexts = [
        engine.new_context(base_url=live_site, viewport={"width": width, "height": height})
        for width, height in sizes
    ]
    problems: list[str] = []
    for context in contexts:
        context.on("weberror", lambda error: problems.append(str(error.error)))
    yield [context.new_page() for context in contexts]
    for context in contexts:
        context.close()
    assert problems == []


def test_the_teacher_only_starts(pages: list[Page], teacher: User) -> None:
    host, alice, bob = pages
    create_references()
    questions = [
        make_question(
            teacher, status=Status.PUBLISHED, statement=f"Question test {number}", time_limit=limit
        )
        for number, limit in ((1, 30), (2, 10))
    ]
    quiz = make_quiz(teacher, *questions)
    sign_in(host, teacher)
    host.goto(f"/quiz/{quiz.pk}/lancer/")
    reading = host.get_by_label("Temps pour lire la bonne réponse")
    expect(reading).to_be_hidden()
    host.get_by_label("Passer à la suite automatiquement").check()
    expect(reading).to_have_value("6")
    check_page(host, "partie-lancer-automatique")
    host.set_viewport_size({"width": 1280, "height": 720})
    host.get_by_role("button", name="Lancer la partie").click()
    pin = host.locator(".lobby__pin").inner_text()[-7:]
    join(alice, pin, "Alice")
    join(bob, pin, "Bob")
    expect(host.get_by_role("button", name="Pause")).to_be_hidden()
    host.get_by_role("button", name="Commencer").click()

    # Both answer long before the 30 seconds: the answer comes at once.
    see(alice, "Question test 1")
    alice.locator("#choices button").nth(1).click()
    see(alice, "Réponse envoyée")
    expect(host.locator('[data-screen="QUESTION_OPEN"]')).to_be_visible()
    bob.locator("#choices button").first.click()
    see(alice, "Juste")
    see(bob, "Faux")
    expect(host.locator("#auto")).to_contain_text("Suite dans")

    # The pause holds the answer on the screen for longer than its time.
    host.get_by_role("button", name="Pause").click()
    expect(host.locator("#auto")).to_contain_text("En pause")
    check_page(host, "ecran-automatique-pause")
    host.set_viewport_size({"width": 1280, "height": 720})
    host.wait_for_timeout(8500)
    expect(host.locator('[data-screen="QUESTION_CLOSED"]')).to_be_visible()
    host.get_by_role("button", name="Reprendre").click()
    expect(host.locator('[data-screen="LEADERBOARD"]')).to_be_visible(timeout=6000)

    # Bob does not answer: the time ends, the answer is shown, and the game reaches its end.
    see(alice, "Question test 2")
    alice.locator("#choices button").nth(1).click()
    see(bob, "Pas de réponse")
    expect(host.locator('[data-screen="QUESTION_CLOSED"]')).to_be_visible()
    expect(host.locator('[data-screen="LEADERBOARD"]')).to_be_visible(timeout=10000)
    see(host, "Bravo à toutes et à tous !")
    expect(host.locator("#auto")).to_be_hidden()
    expect(alice.locator('[data-screen="finished"]')).to_be_visible()
