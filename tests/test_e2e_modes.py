"""The end of a game, an assessment, the sounds and the certificate, in real browsers."""

from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, expect
from pytest_django import Settings

from apps.accounts.models import User
from apps.classrooms.models import Classroom
from apps.games.domain.modes import Mode
from apps.games.domain.states import Action, State
from apps.games.models import Answer, Game, Player
from apps.games.services import hosting
from apps.questions.domain.drafts import Kind
from tests.browser import SCREENSHOTS, check_page, off_the_loop, sign_in
from tests.factories import (
    add_file,
    add_player,
    create_references,
    make_game,
    make_image,
    picture_question,
)
from tests.test_e2e_guide import give_answer
from tests.test_e2e_live import Network, join
from tests.test_game_modes import play
from tests.test_game_services import TEXT, command

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture(autouse=True)
def references(transactional_db: None) -> None:
    create_references()


@pytest.fixture
def host(browser: Browser, live_site: str) -> Iterator[Page]:
    context = browser.new_context(base_url=live_site, viewport={"width": 1280, "height": 720})
    problems: list[str] = []
    context.on("weberror", lambda error: problems.append(str(error.error)))
    yield context.new_page()
    context.close()
    assert problems == []


@pytest.fixture
def phones(browser: Browser, live_site: str) -> Iterator[list[BrowserContext]]:
    size = {"width": 390, "height": 780}
    contexts = [browser.new_context(base_url=live_site, viewport=size) for _ in range(2)]  # type: ignore[arg-type]
    yield contexts
    for context in contexts:
        context.close()


@pytest.fixture
def no_countdown(settings: Settings) -> None:
    """Whole games are played by the services, before a browser opens them."""
    settings.GAME_COUNTDOWN_SECONDS = 0


def open_as(context: BrowserContext, game: Game, token: str, live_site: str) -> Page:
    context.add_cookies([{"name": "player_session", "value": token, "url": live_site}])
    page = context.new_page()
    page.goto(f"/jeu/{game.public_id}/")
    return page


def shoot(page: Page, name: str) -> None:
    page.wait_for_timeout(300)
    page.screenshot(path=SCREENSHOTS / f"{name}.png")


def test_awards_goal_and_private_results(
    host: Page,
    phones: list[BrowserContext],
    teacher: User,
    live_site: str,
    no_countdown: None,
) -> None:
    game = make_game(teacher, *[{}] * 5)
    names = ("Alice", "Bob", "Chloé", "David")
    # Nobody is online, so that the clock of the site does not close a question before the test.
    entries = off_the_loop(
        lambda: {name: add_player(game, name, connected=False) for name in names}
    )
    alice, bob, chloe, david = (entries[name][0] for name in names)
    first: dict[Player, int] = {alice: 2, bob: 1, chloe: 2, david: 2}
    others = [{alice: 2, bob: 1, chloe: 1, david: 1}, *[{alice: 2, bob: 2, chloe: 2, david: 1}] * 3]
    off_the_loop(lambda: play(game, first, *others))
    sign_in(host, teacher)
    host.goto(f"/parties/{game.public_id}/")
    expect(host.locator('[data-screen="LEADERBOARD"]')).to_contain_text("Réussite de la classe")
    # Two of the four players are in the lower half: the screen stops at the podium.
    expect(host.locator('[data-screen="LEADERBOARD"] [data-ranking="players"] li')).to_have_count(3)
    check_page(host, "ecran-classement-objectif")
    host.set_viewport_size({"width": 1280, "height": 720})
    top = open_as(phones[0], game, entries["Alice"][1], live_site)
    low = open_as(phones[1], game, entries["David"][1], live_site)
    # David is not in the table: he stands below it, on his own phone only.
    expect(low.locator('[data-screen="leaderboard"]')).to_contain_text("4e place sur 4")
    expect(low.locator('[data-screen="leaderboard"]')).to_contain_text("pour gagner une place")
    expect(low.locator("#standings li")).to_have_count(4)
    expect(low.locator("#standings .ranking__apart")).to_contain_text("David (toi)")
    expect(top.locator("#standings li")).to_have_count(3)
    expect(top.locator("#standings")).not_to_contain_text("David")
    check_page(low, "eleve-classement-place")
    check_page(top, "eleve-classement-premier")

    host.get_by_role("button", name="Voir le podium").click()
    expect(host.locator("#awards li")).to_have_count(2)
    host.wait_for_timeout(10500)
    shoot(host, "ecran-prix")
    expect(host.locator("#awards")).to_contain_text("Précision")
    expect(host.locator("#awards")).to_contain_text("Belle série")
    expect(host.locator("#awards")).not_to_contain_text("David")
    check_page(host, "ecran-prix")
    expect(top.locator('[data-screen="finished"]')).to_contain_text("Prix « Précision »")
    expect(low.locator('[data-screen="finished"]')).to_contain_text("Tu as trouvé 1 bonne réponse.")
    expect(low.locator('[data-screen="finished"]')).not_to_contain_text("place sur")
    check_page(top, "eleve-prix")
    check_page(low, "eleve-progres")
    low.get_by_role("link", name="S'entraîner : Articles (A1)").click()
    expect(low.get_by_role("radio", name="Articles")).to_be_checked()


def test_assessment(
    host: Page, phones: list[BrowserContext], teacher: User, live_site: str
) -> None:
    quiz = make_game(teacher, {"explanation": "Explication test"}, TEXT).quiz
    assert quiz
    sign_in(host, teacher)
    host.goto(f"/quiz/{quiz.pk}/lancer/")
    host.get_by_label("Mode de jeu").select_option(label="Évaluation")
    expect(host.get_by_label("Nombre d'équipes")).to_be_hidden()
    check_page(host, "partie-lancer-evaluation")
    host.set_viewport_size({"width": 1280, "height": 720})
    host.get_by_role("button", name="Lancer la partie").click()
    expect(host.get_by_text("pas de classement")).to_be_visible()
    game = Game.objects.latest("pk")
    assert game.mode == Mode.EVALUATION
    _, token = off_the_loop(lambda: add_player(game, "Alice", connected=False))
    alice = open_as(phones[0], game, token, live_site)
    host.get_by_role("button", name="Commencer").click()
    alice.get_by_role("button", name="Choix A").click()
    expect(alice.get_by_role("heading", name="C'est enregistré")).to_be_visible(timeout=15000)
    expect(host.get_by_role("heading", name="Réponses enregistrées")).to_be_visible()
    check_page(host, "ecran-evaluation")
    check_page(alice, "eleve-evaluation")
    host.get_by_role("button", name="Question suivante").click()
    alice.get_by_label("Ta réponse").fill("été", timeout=15000)
    alice.get_by_role("button", name="Envoyer", exact=True).click()
    host.get_by_role("button", name="Terminer l'évaluation").click(timeout=15000)
    expect(host.get_by_role("heading", name="Évaluation terminée")).to_be_visible()
    end = alice.locator('[data-screen="finished"]')
    expect(end).to_contain_text("1 bonne réponse sur 2")
    expect(end).to_contain_text("Bonne réponse : Choix B")
    expect(end).to_contain_text("Explication test")
    expect(end).not_to_contain_text("place")
    check_page(host, "ecran-evaluation-fin")
    check_page(alice, "eleve-evaluation-fin")


def test_sounds(host: Page, teacher: User) -> None:
    sign_in(host, teacher)
    host.goto("/parties/sons/")
    host.get_by_label("Café du matin", exact=False).first.check()
    check_page(host, "sons")
    game = make_game(teacher)
    off_the_loop(lambda: add_player(game, "Alice", connected=False))
    host.set_viewport_size({"width": 1280, "height": 720})
    host.goto(f"/parties/{game.public_id}/")
    # The name fades in once the live connection answers.
    expect(host.locator("#players li")).to_have_count(1)
    host.locator("summary", has_text="Réglages du son").click()
    expect(host.get_by_label("Musique d'attente")).to_have_value("attente-calme")
    check_page(host, "ecran-reglages-son")
    loaded = "performance.getEntriesByType('resource').map((item) => item.name).join(' ')"
    host.wait_for_function(f"{loaded}.includes('attente-calme')")
    assert "attente-joueuse" not in host.evaluate(loaded)
    # The phone of a pupil loads no sound at all.
    assert "sounds" not in host.request.get("/rejoindre/").text()
    # Every file can be decoded, and a loop is a little longer than its music.
    durations = host.evaluate("""async () => {
        const { LOOPS } = await import(document.querySelector('script[src*=host]').src
            .replace('host.js', 'sound.js'));
        const context = new OfflineAudioContext(1, 1, 44100);
        const all = [...document.querySelectorAll('#sounds li')].map(async ({ dataset }) => {
            const file = await fetch(dataset.address);
            const { duration } = await context.decodeAudioData(await file.arrayBuffer());
            return [dataset.sound, duration, LOOPS[dataset.sound] ?? 0];
        });
        return Promise.all(all);
    }""")
    assert len(durations) == 19
    for name, duration, loop in durations:
        assert duration > (loop + 0.3 if loop else 0.4), name


def test_certificate(host: Page, teacher: User, no_countdown: None) -> None:
    game = make_game(teacher)
    alice, _ = off_the_loop(lambda: add_player(game, "Alice", connected=False))
    off_the_loop(lambda: play(game, {alice: 2}))
    off_the_loop(lambda: command(game, Action.END))
    sign_in(host, teacher)
    host.goto(f"/parties/{game.public_id}/certificat/")
    sent: list[str] = []
    host.on("request", lambda request: sent.append(request.url))
    host.get_by_label("Nom de l'élève").fill("Élève Test")
    expect(host.locator(".certificate")).to_contain_text("Élève Test")
    check_page(host, "certificat")
    assert sent == []
    host.pdf(path=SCREENSHOTS / "certificat.pdf")


def test_guided_tour(host: Page, teacher: User) -> None:
    teacher.tour_seen_at = None
    teacher.save()
    sign_in(host, teacher)
    tour = host.get_by_role("dialog")
    expect(tour.get_by_role("heading", name="Préparez un quiz")).to_be_visible()
    tour.get_by_role("button", name="Suivant").click()
    expect(tour.get_by_role("heading", name="Testez-le sans élèves")).to_be_focused()
    check_page(host, "visite-guidee")
    with host.expect_response("**/espace/visite/"):
        tour.get_by_role("button", name="Passer la visite").click()
    host.reload()
    expect(tour).to_be_hidden()
    host.get_by_role("button", name="Visite guidée").click()
    for _ in range(4):
        tour.get_by_role("button", name="Suivant").click()
    tour.get_by_role("button", name="Terminer").click()
    expect(tour).to_be_hidden()


def test_checks_beside_the_question_form(host: Page, teacher: User) -> None:
    picture = add_file(teacher, "image", make_image(size=(400, 300)), name="Une pomme rouge")
    sign_in(host, teacher)
    host.goto("/questions/nouvelle/qcm/")
    expect(host.get_by_text("Les quatre réponses sont justes")).to_be_visible()
    checks = host.locator("#checks")
    host.get_by_label("Énoncé").fill("Complète : Je mange une ___.")
    host.get_by_label("Choix 1").fill("pomme")
    host.get_by_label("Choix 2").fill("Pomme !")
    expect(checks).to_contain_text("Deux choix ne changent que par un accent")
    expect(checks).to_contain_text("La bonne réponse n'est pas encore indiquée.")
    host.get_by_label("Choix 2").fill("chaise")
    host.get_by_label("Bonne réponse").select_option(label="Choix 1")
    expect(checks).to_contain_text("L'explication manque")
    host.get_by_label("Image", exact=True).select_option(str(picture.pk))
    expect(checks).to_contain_text("L'image montre peut-être la réponse")
    expect(host.locator("#big-screen")).to_contain_text("chaise")
    check_page(host, "question-verifications")
    host.get_by_label("Image", exact=True).select_option("")
    host.get_by_label("Explication").fill("« Pomme » est un fruit.")
    expect(checks).to_contain_text("Rien à signaler")


def test_code_in_large_and_report(host: Page, teacher: User, no_countdown: None) -> None:
    classroom = Classroom.objects.create(name="Classe test", start_year=2026, teacher=teacher)
    game = make_game(teacher, {}, TEXT)
    sign_in(host, teacher)
    host.goto(f"/parties/{game.public_id}/")
    host.get_by_role("button", name="Agrandir").click()
    expect(host.get_by_role("dialog", name="Code QR de la partie")).to_be_visible()
    check_page(host, "ecran-code-agrandi")
    host.get_by_role("button", name="Fermer", exact=True).click()
    host.goto("/parties/affiche/")
    check_page(host, "affiche")
    host.pdf(path=SCREENSHOTS / "affiche.pdf")

    def play_twice() -> None:
        assert game.quiz
        later = hosting.create_game(game.quiz, teacher=teacher, classroom=classroom)
        Game.objects.filter(pk=game.pk).update(classroom=classroom)
        for one, typed in ((game, "hiver"), (later, "été")):
            alice, bob = (add_player(one, name, connected=False)[0] for name in ("Alice", "Bob"))
            play(one, {alice: 2, bob: 1}, {alice: typed, bob: "hiver"})
            command(one, Action.END)

    off_the_loop(play_twice)
    host.goto(f"/parties/{game.public_id}/rapport/")
    expect(host.get_by_role("heading", name="À reprendre en classe")).to_be_visible()
    check_page(host, "rapport-complet")
    host.goto(f"/classes/{classroom.pk}/")
    expect(host.get_by_text("▲")).not_to_have_count(0)
    check_page(host, "classe-avant-apres")
    host.get_by_role("button", name="Créer un quiz de révision").click()
    expect(host.get_by_role("heading", name="Révision – Classe test")).to_be_visible()


def join_late(page: Page, pin: str) -> None:
    page.goto("/")
    page.get_by_label("Code PIN de la partie").fill(pin)
    page.get_by_role("button", name="Rejoindre").click()
    page.get_by_label("Ton nom de joueur").fill("Carla")
    page.get_by_role("button", name="Entrer dans la partie").click()
    expect(page.locator('[data-screen="late"]')).to_be_visible(timeout=15000)


@pytest.mark.parametrize("mode", list(Mode))
def test_a_complete_game_in_each_mode(
    host: Page, phones: list[BrowserContext], browser: Browser, teacher: User, mode: Mode
) -> None:
    """Every kind of question, and a phone that loses the network in the middle of each one."""
    order = TEXT | {"kind": Kind.ORDRE, "answers": ("Je", "suis", "ici.")}
    quiz = make_game(teacher, {}, TEXT, order, picture_question(teacher)).quiz
    assert quiz
    sign_in(host, teacher)
    host.goto(f"/quiz/{quiz.pk}/lancer/")
    host.get_by_label("Mode de jeu").select_option(value=mode.value)
    host.get_by_role("button", name="Lancer la partie").click()
    pin = host.locator(".lobby__pin").inner_text()[-7:]
    game = Game.objects.latest("pk")
    assert game.mode == mode
    assert bool(game.team_count) == (mode is Mode.EQUIPES)
    alice, bob = (context.new_page() for context in phones)
    carla = browser.new_page(base_url=host.url.split("/parties")[0])
    network = Network(bob)
    join(alice, pin, "Alice")
    join(bob, pin, "Bob")
    host.get_by_role("button", name="Commencer").click()
    questions = list(game.questions.order_by("position"))
    for number, question in enumerate(questions):
        for page in (alice, bob):
            title = page.locator('[data-screen="question"]').get_by_role(
                "heading", name=question.statement
            )
            expect(title).to_be_visible(timeout=15000)
        if number == 0:
            # Too late for this question, but in the game for the next one.
            join_late(carla, pin)
        else:
            expect(carla.locator('[data-screen="question"]')).to_be_visible(timeout=15000)
        network.cut()
        expect(bob.get_by_text("Reconnexion…")).to_be_visible()
        give_answer(alice, question)
        give_answer(bob)
        if number:
            give_answer(carla)
        network.is_down = False
        # Bob's answer leaves when he is back, then the question closes by itself.
        following = host.locator('[data-command="game.next"]:visible')
        expect(following).to_be_visible(timeout=20000)
        following.click()
        if mode.is_competitive:
            expect(host.locator('[data-screen="LEADERBOARD"]')).to_be_visible()
            following.click()
    for page in (alice, bob, carla):
        expect(page.locator('[data-screen="finished"]')).to_be_visible(timeout=15000)
    if mode.is_competitive:
        expect(host.locator("#podium li")).to_have_count(min(3, game.team_count or 3))
    game.refresh_from_db()
    assert game.state == State.FINISHED
    answers = Answer.objects.filter(participation__question__game=game)
    assert answers.count() == 3 * len(questions) - 1
    scores = dict(game.players.values_list("nickname", "score"))
    assert scores["Alice"] > scores["Bob"]
    host.goto(f"/parties/{game.public_id}/rapport/")
    expect(host.get_by_role("heading", level=1)).to_be_visible()
    with host.expect_download() as download:
        host.get_by_role("link", name="Joueurs (CSV)").click()
    exported = download.value.path().read_text(encoding="utf-8-sig")
    assert all(name in exported for name in ("Alice", "Bob", "Carla"))
    carla.close()
