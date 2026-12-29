"""The celebration at the end, in the engines of Chrome and of Safari, with the size of a phone."""

from collections.abc import Iterator
from typing import Any

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, expect
from pytest_django import Settings

from apps.accounts.models import User
from apps.games.domain.states import Action
from apps.games.models import Game, Player
from apps.games.tokens import hash_player_token
from tests.browser import SCREENSHOTS, check_page, off_the_loop
from tests.factories import add_player, create_references, make_game
from tests.test_e2e_modes import open_as
from tests.test_game_modes import play
from tests.test_game_services import command

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]
NAMES = ("Alice", "Bob", "Chloé", "David", "Emma")
ON, OFF = "Activer les animations", "Arrêter les animations"
# Pictures drawn in one second.
SPEED = """new Promise((resolve) => { let count = 0; const start = performance.now();
    const turn = () => { count += 1;
        if (performance.now() - start < 1000) requestAnimationFrame(turn); else resolve(count); };
    requestAnimationFrame(turn); })"""
# A locked phone hides the page.
LOCK = """Object.defineProperty(document, "hidden", { get: () => window.isLocked ?? true });"""
UNLOCK = "window.isLocked = false; document.dispatchEvent(new Event('visibilitychange'))"


@pytest.fixture(params=["chromium", "webkit"])
def engine(request: pytest.FixtureRequest) -> Browser:
    name = "browser" if request.param == "chromium" else "webkit"
    found: Browser = request.getfixturevalue(name)
    return found


@pytest.fixture
def new_phone(engine: Browser, live_site: str) -> Iterator[Any]:
    contexts: list[BrowserContext] = []
    problems: list[str] = []

    def create(**options: Any) -> BrowserContext:
        size: Any = {"width": 390, "height": 664}
        context = engine.new_context(base_url=live_site, viewport=size, has_touch=True, **options)
        context.on("weberror", lambda error: problems.append(str(error.error)))
        contexts.append(context)
        return context

    yield create
    for context in contexts:
        context.close()
    assert problems == []


@pytest.fixture
def game(teacher: User, live_site: str, settings: Settings) -> Game:
    """Before the podium: three winners, David with a good result and Emma without."""
    settings.GAME_COUNTDOWN_SECONDS = 0
    create_references()
    game = make_game(teacher, *[{}] * 5)

    def prepare() -> None:
        players = [add_player(game, name, connected=False)[0] for name in NAMES]
        *best, last = players
        play(game, *[{**dict.fromkeys(best, 2), last: 1}] * 5)
        for place, player in enumerate(players):
            Player.objects.filter(pk=player.pk).update(score=(4 - place) * 100)

    off_the_loop(prepare)
    return game


def token_of(game: Game, name: str) -> str:
    """A new cookie for this player: only its fingerprint is stored."""
    token = f"jeton-test-{NAMES.index(name)}"
    Player.objects.filter(game=game, nickname=name).update(token_hash=hash_player_token(token))
    return token


def expect_playing(page: Page, *, is_playing: bool, timeout: float = 5000) -> None:
    locator = page.locator("#feast.is-playing")
    expect(locator).to_have_count(int(is_playing), timeout=timeout)


def test_every_group_has_its_celebration(
    new_phone: Any, game: Game, live_site: str, engine: Browser
) -> None:
    pages = {name: open_as(new_phone(), game, token_of(game, name), live_site) for name in NAMES}
    for page in pages.values():
        expect(page.locator('[data-screen="leaderboard"]')).to_be_visible()
    off_the_loop(lambda: command(game, Action.NEXT))
    first, third = pages["Alice"], pages["Chloé"]
    expect(first.get_by_text("Regarde le grand écran !")).to_be_visible()
    # The third place appears first, as on the big screen. The winner still waits.
    expect(third.locator("#feast")).to_be_visible()
    expect(third.locator("#feast")).to_contain_text("3e place")
    expect(first.locator("#feast")).to_be_hidden()
    expect_playing(third, is_playing=True)

    expect(first.locator("#feast")).to_be_visible(timeout=6000)
    expect_playing(first, is_playing=True)
    assert first.locator(".confetti i").count() == 116
    speed = first.evaluate(SPEED)
    # The number only means something on a machine that keeps up with a page where nothing moves.
    # WebKit draws without a graphics card here, and the shared machine of the checks reaches 27.
    still = new_phone().new_page().evaluate(SPEED)
    print(f"{engine.browser_type.name}: {speed} pictures in one second, {still} without movement")
    enough = 30 if engine.browser_type.name == "chromium" else 20
    assert speed >= enough or still < 50
    first.screenshot(path=SCREENSHOTS / f"fete-gagnant-{engine.browser_type.name}.png")
    expect(first.locator("#feast")).to_contain_text("1re place")
    expect(first.locator("#feast")).to_contain_text("Tu as tout réussi")

    david, emma = pages["David"], pages["Emma"]
    expect(david.locator("#feast")).to_contain_text("Très beau résultat !")
    david.screenshot(path=SCREENSHOTS / f"fete-reussite-{engine.browser_type.name}.png")
    expect(emma.locator("#feast")).to_contain_text("Merci d'avoir joué !")
    expect(emma.locator(".confetti")).to_have_count(0)
    expect(emma.locator('[data-screen="finished"]')).not_to_contain_text("place sur")
    emma.screenshot(path=SCREENSHOTS / f"fete-merci-{engine.browser_type.name}.png")
    # A touch ends the effects. The link under the card works at once.
    expect(emma.get_by_role("link", name="S'entraîner : Articles (A1)")).to_be_visible()
    first.locator("#feast").tap()
    expect_playing(first, is_playing=False, timeout=300)
    expect(first.locator(".confetti")).to_have_count(0)

    # The card stays after a refresh, and the confetti do not come back.
    first.reload()
    expect(first.locator("#feast")).to_contain_text("1re place")
    first.wait_for_timeout(500)
    expect_playing(first, is_playing=False)
    if engine.browser_type.name == "chromium":
        for name in ("Alice", "David", "Emma"):
            check_page(pages[name], f"fete-{name}")


def test_a_phone_locked_or_opened_after_the_end(new_phone: Any, game: Game, live_site: str) -> None:
    locked = new_phone()
    locked.add_init_script(LOCK)
    page = open_as(locked, game, token_of(game, "Alice"), live_site)
    off_the_loop(lambda: command(game, Action.NEXT))
    page.wait_for_timeout(6500)
    expect_playing(page, is_playing=False)
    page.evaluate(UNLOCK)
    expect_playing(page, is_playing=True)

    # Loaded again after the end, as iPhones do: the celebration still comes, without a wait.
    late = open_as(new_phone(), game, token_of(game, "Bob"), live_site)
    expect(late.locator("#feast")).to_contain_text("2e place")
    expect_playing(late, is_playing=True)


def test_reduced_motion_and_the_choice_of_the_person(
    new_phone: Any, game: Game, live_site: str
) -> None:
    page = open_as(new_phone(reduced_motion="reduce"), game, token_of(game, "Alice"), live_site)
    expect(page.locator('[data-screen="leaderboard"]')).to_be_visible()
    off_the_loop(lambda: command(game, Action.NEXT))
    # Without movement too, the phone does not come before the big screen.
    expect(page.get_by_text("Regarde le grand écran !")).to_be_visible()
    expect(page.locator("#feast")).to_be_visible(timeout=7000)
    assert page.evaluate("document.getAnimations().length") == 0
    expect(page.locator(".confetti")).to_have_count(0)
    page.get_by_role("button", name=ON).click()
    expect_playing(page, is_playing=True)
    expect(page.locator(".confetti")).not_to_have_count(0)
    # Remembered on this device, and reversible.
    page.reload()
    button = page.get_by_role("button", name=OFF)
    expect(button).to_be_visible()
    assert page.evaluate("document.documentElement.dataset.motion") == "full"
    button.click()
    expect(page.get_by_role("button", name=ON)).to_be_visible()
    assert page.evaluate("localStorage.getItem('mej-mouvement')") is None
