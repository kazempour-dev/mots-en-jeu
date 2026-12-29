"""A whole game in real browsers: one teacher, three students, one bad connection."""

import re
from collections.abc import Iterator
from typing import Any

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, WebSocketRoute, expect

from apps.accounts.models import User
from apps.classrooms.models import Classroom
from apps.games.models import Player
from apps.games.services.hosting import create_game
from apps.questions.domain.drafts import MIN_TIME, Kind
from apps.questions.models import MediaFile, Question, Status
from apps.questions.services.pictures import load_pictures
from apps.quizzes.models import Quiz
from tests.browser import check_page, reach_with_keyboard, sign_in
from tests.factories import (
    MP3,
    add_file,
    create_references,
    make_image,
    make_question,
    make_quiz,
)

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def contexts(browser: Browser, live_site: str) -> Iterator[list[BrowserContext]]:
    contexts = [
        browser.new_context(base_url=live_site, viewport={"width": 320, "height": 640})
        for _ in range(4)
    ]
    problems: list[str] = []
    for context in contexts:
        context.on("weberror", lambda error: problems.append(str(error.error)))
        context.on(
            "console",
            lambda message: problems.append(message.text) if "Policy" in message.text else None,
        )
    yield contexts
    for context in contexts:
        context.close()
    assert problems == []


class Network:
    """Cuts the WebSocket of one browser, and refuses new ones until it is restored."""

    def __init__(self, page: Page) -> None:
        self.is_down = False
        self.routes: list[WebSocketRoute] = []
        page.route_web_socket(re.compile("/ws/"), self._connect)

    def _connect(self, route: WebSocketRoute) -> None:
        if self.is_down:
            route.close(code=1011)
            return
        route.connect_to_server()
        self.routes.append(route)

    def cut(self) -> None:
        self.is_down = True
        self.routes.pop().close(code=1011)


@pytest.fixture
def quiz(transactional_db: None, teacher: User) -> Quiz:
    create_references()
    questions = [
        make_question(teacher, status=Status.PUBLISHED, **draft)
        for draft in (
            {
                "statement": "Question test avec des choix",
                "explanation": "Explication test",
                "time_limit": 60,
            },
            {
                "statement": "Question test à écrire",
                "kind": Kind.TEXTE,
                "choices": (),
                "correct_choice": None,
                "answers": ("été",),
                "time_limit": 60,
            },
            {"statement": "Question test sans réponse", "time_limit": MIN_TIME},
        )
    ]
    return make_quiz(teacher, *questions)


def join(page: Page, pin: str, nickname: str) -> None:
    page.goto("/")
    page.get_by_label("Code PIN de la partie").fill(pin)
    page.get_by_role("button", name="Rejoindre").click()
    page.get_by_label("Ton nom de joueur").fill(nickname)
    page.get_by_role("button", name="Entrer dans la partie").click()
    expect(page.get_by_role("heading", name="C'est bon, tu es dans la partie !")).to_be_visible()


def see(page: Page, heading: str) -> None:
    expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible(timeout=15000)


def test_full_game(contexts: list[BrowserContext], teacher: User, quiz: Quiz) -> None:
    host, alice, bob, chloe = (context.new_page() for context in contexts)
    network = Network(chloe)

    sign_in(host, teacher)
    Classroom.objects.create(name="Classe test", start_year=2026, teacher=teacher)
    host.goto(f"/quiz/{quiz.pk}/lancer/")
    check_page(host, "partie-lancer")
    host.get_by_role("button", name="Lancer la partie").click()
    pin = host.locator(".lobby__pin").inner_text()[-7:]
    expect(host.get_by_role("button", name="Commencer")).to_be_disabled()
    for page, nickname in ((alice, "Alice"), (bob, "Bob"), (chloe, "Chloé")):
        join(page, pin, nickname)
    expect(host.locator("#players li")).to_have_count(3)
    check_page(host, "ecran-attente")
    check_page(alice, "eleve-attente")

    # First question. Chloé loses the network, answers, and the answer leaves on her return.
    host.get_by_role("button", name="Commencer").click()
    for page in (alice, bob, chloe):
        see(page, "Question test avec des choix")
    check_page(host, "ecran-question")
    check_page(alice, "eleve-question")
    alice.get_by_role("button", name="Choix B").click()
    see(alice, "Réponse envoyée")
    check_page(alice, "eleve-envoyee")
    network.cut()
    expect(chloe.get_by_text("Reconnexion…")).to_be_visible()
    chloe.get_by_role("button", name="Choix B").click()
    expect(chloe.get_by_text("Ta réponse partira dès le retour du réseau.")).to_be_visible()
    check_page(chloe, "eleve-reconnexion")
    network.is_down = False
    see(chloe, "Réponse envoyée")
    expect(chloe.get_by_text("Connexion rétablie")).to_be_visible()
    # A reload in the middle of the question changes nothing.
    bob.reload()
    bob.get_by_role("button", name="Choix A").click()

    # Everybody answered: the question closes by itself.
    see(alice, "Juste")
    see(chloe, "Juste")
    see(bob, "Faux")
    expect(bob.get_by_text("Explication test")).to_be_visible()
    alice.get_by_role("button", name="J'ai compris").click()
    bob.get_by_role("button", name="À revoir").click()
    expect(host.locator('[data-field="understood"]')).to_have_text("1")
    expect(host.locator('[data-field="to-review"]')).to_have_text("1")
    bob.get_by_text("Signaler une erreur").click()
    check_page(bob, "eleve-resultat-faux")
    bob.get_by_role("button", name="Envoyer le signalement").click()
    expect(bob.get_by_text("Merci, c'est signalé.")).to_be_visible()
    check_page(alice, "eleve-resultat")
    check_page(host, "ecran-reponse")

    host.get_by_role("button", name="Voir le classement").click()
    see(host, "Classement")
    see(alice, "Classement")
    check_page(host, "ecran-classement")
    check_page(alice, "eleve-classement")

    # Second question, with the accent buttons. The teacher closes it.
    host.get_by_role("button", name="Question suivante").click()
    see(alice, "Question test à écrire")
    alice.get_by_role("button", name="é", exact=True).click()
    alice.get_by_label("Ta réponse").press_sequentially("t")
    alice.get_by_role("button", name="é", exact=True).click()
    check_page(alice, "eleve-texte")
    alice.get_by_role("button", name="Envoyer", exact=True).click()
    see(alice, "Réponse envoyée")
    bob.get_by_label("Ta réponse").fill("ete")
    bob.get_by_label("Ta réponse").press("Enter")
    see(bob, "Réponse envoyée")
    # The teacher's screen comes back to the same place after a reload.
    host.reload()
    host.get_by_role("button", name="Fermer la question").click()
    see(alice, "Juste")
    see(bob, "Presque juste")
    see(chloe, "Pas de réponse")
    check_page(bob, "eleve-resultat-presque")
    check_page(host, "ecran-reponse-texte")

    # Third question: nobody answers, the clock closes it.
    host.get_by_role("button", name="Voir le classement").click()
    host.get_by_role("button", name="Question suivante").click()
    see(alice, "Question test sans réponse")
    see(alice, "Pas de réponse")
    host.get_by_role("button", name="Voir le classement").click()
    host.get_by_role("button", name="Voir le podium").click()
    see(host, "Bravo à toutes et à tous !")
    see(alice, "Partie terminée")
    expect(alice.locator('[data-screen="finished"]')).to_contain_text("1re place")
    # Third of three: a progress and a distance, never a last place.
    expect(bob.locator('[data-screen="finished"]')).to_contain_text("pour gagner une place")
    expect(bob.locator('[data-screen="finished"]')).not_to_contain_text("place sur")
    check_page(host, "ecran-podium")
    check_page(alice, "eleve-fin")
    assert transferred_bytes(alice) < 200_000

    host.get_by_role("link", name="Voir le rapport").click()
    expect(host.get_by_role("rowheader", name="Alice")).to_be_visible()
    check_page(host, "rapport-partie")
    host.get_by_label("Classe (facultatif)").select_option(label="Classe test (2026-2027)")
    host.get_by_role("button", name="Enregistrer la classe").click()
    with host.expect_download() as download:
        host.get_by_role("link", name="Exporter les questions (CSV)").click()
    assert "Question test à écrire" in download.value.path().read_text()
    host.goto("/classes/")
    check_page(host, "classes")
    host.get_by_role("link", name="Classe test", exact=True).click()
    expect(host.get_by_role("link", name="Quiz test")).to_be_visible()
    check_page(host, "rapport-classe")
    host.get_by_role("link", name="Modifier la classe").click()
    check_page(host, "classe-modifier")


def transferred_bytes(page: Page) -> int:
    """Uncompressed weight of the page."""
    page.reload()
    page.wait_for_load_state("networkidle")
    script = """performance.getEntriesByType('resource')
        .reduce((sum, item) => sum + item.decodedBodySize, 0)"""
    return int(page.evaluate(script))


def test_teacher_removes_a_player_and_ends(
    contexts: list[BrowserContext], teacher: User, quiz: Quiz
) -> None:
    host, alice = contexts[0].new_page(), contexts[1].new_page()
    sign_in(host, teacher)
    host.goto(f"/quiz/{quiz.pk}/lancer/")
    host.get_by_role("button", name="Lancer la partie").click()
    pin = host.locator(".lobby__pin").inner_text()[-7:]
    join(alice, pin, "Alice")
    host.get_by_role("button", name="Fermer l'entrée").click()
    expect(host.get_by_role("button", name="Entrée fermée – ouvrir")).to_be_visible()

    host.get_by_role("button", name="Alice – retirer de la partie").click()
    expect(host.get_by_role("button", name="Annuler")).to_be_focused()
    check_page(host, "ecran-confirmation")
    host.get_by_role("button", name="Retirer", exact=True).click()
    see(alice, "Tu n'es plus dans la partie")
    check_page(alice, "eleve-retire")
    expect(host.get_by_text("En attente des joueurs…")).to_be_visible()

    host.get_by_role("button", name="Terminer la partie").click()
    host.get_by_role("button", name="Terminer", exact=True).click()
    see(host, "Bravo à toutes et à tous !")
    host.get_by_role("link", name="Retour aux parties").click()
    check_page(host, "parties")


def test_quiz_pages(contexts: list[BrowserContext], teacher: User, quiz: Quiz) -> None:
    User.objects.create_user("collegue@example.test", "Collegue Test")
    page = contexts[0].new_page()
    sign_in(page, teacher)
    page.goto("/quiz/")
    check_page(page, "quiz-liste")
    page.get_by_role("link", name="Nouveau quiz").click()
    page.get_by_role("link", name="Choisir moi-même").click()
    check_page(page, "quiz-titre")
    page.get_by_label("Titre").fill("Quiz test 2")
    page.get_by_role("button", name="Créer et choisir les questions").click()
    check_page(page, "quiz-ajouter")
    page.get_by_label("Toute la page").check()
    page.get_by_role("button", name="Ajouter la sélection").click()
    expect(page.get_by_text("Questions ajoutées : 3.")).to_be_visible()
    page.get_by_role("link", name="Terminer").click()
    check_page(page, "quiz-detail")
    page.get_by_role("link", name="Partager").click()
    check_page(page, "quiz-partager")
    page.get_by_label("Collegue Test").check()
    page.get_by_role("button", name="Enregistrer").click()
    expect(page.get_by_text("Partagé avec : Collegue Test.")).to_be_visible()

    page.goto("/rejoindre/")
    page.get_by_role("button", name="Rejoindre").click()
    expect(page.get_by_role("alert")).to_have_text("Entre le code à 6 chiffres.")
    page.get_by_label("Code PIN de la partie").fill("12")
    page.get_by_role("button", name="Rejoindre").click()
    expect(page.get_by_role("alert")).to_contain_text("Aucune partie n'a ce code.")
    check_page(page, "rejoindre-erreur")

    game = create_game(quiz, teacher=teacher)
    page.goto(f"/rejoindre/{game.pin}/")
    expect(page.get_by_label("Ton nom de joueur")).to_have_accessible_description(
        re.compile("Prénom ou pseudonyme. N'écris pas ton nom de famille.")
    )
    check_page(page, "rejoindre")


@pytest.fixture
def order_question(transactional_db: None, teacher: User) -> Question:
    create_references()
    question = make_question(
        teacher,
        status=Status.PUBLISHED,
        statement="Remets les mots de test dans le bon ordre.",
        kind=Kind.ORDRE,
        choices=(),
        correct_choice=None,
        answers=("Je", "suis", "à", "l'école", "aujourd'hui"),
        time_limit=60,
    )
    question.image = add_file(teacher, "image", make_image(size=(400, 300)))
    question.audio = add_file(teacher, "audio", MP3, name="son-test")
    question.save()
    return question


def build_sentence(page: Page, words: list[str]) -> None:
    for word in words:
        page.locator("[data-bank]").get_by_role("button", name=word, exact=True).click()


def test_team_game_with_word_order(
    contexts: list[BrowserContext], teacher: User, order_question: Question
) -> None:
    host, alice, bob, chloe = (context.new_page() for context in contexts)
    quiz = make_quiz(teacher, order_question)
    sign_in(host, teacher)
    host.goto(f"/quiz/{quiz.pk}/lancer/")
    host.get_by_label("Mode de jeu").select_option(label="Équipes")
    host.get_by_label("Nombre d'équipes").select_option(label="2 équipes")
    check_page(host, "partie-lancer-equipes")
    host.get_by_role("button", name="Lancer la partie").click()
    pin = host.locator(".lobby__pin").inner_text()[-7:]
    for page, nickname in ((alice, "Alice"), (bob, "Bob"), (chloe, "Chloé")):
        join(page, pin, nickname)
    expect(host.get_by_role("button", name="Chloé Équipe 1 – retirer")).to_be_visible()
    check_page(host, "ecran-equipes-attente")
    check_page(bob, "eleve-equipe-attente")

    host.get_by_role("button", name="Commencer").click()
    see(alice, "Remets les mots de test dans le bon ordre.")
    for page in (host, alice):
        image = page.get_by_role("img", name="Image test")
        expect(image).to_be_visible()
        assert image.evaluate("image => image.decode().then(() => image.naturalWidth)") == 400
    expect(host.locator("audio")).to_be_visible()
    expect(alice.get_by_text("Écoute l'audio au grand écran.")).to_be_visible()
    expect(host.locator("#open-words li")).to_have_count(5)
    check_page(host, "ecran-ordre")

    # An incomplete sentence stays on the phone. A word can be taken back.
    build_sentence(alice, ["suis", "Je"])
    alice.get_by_role("button", name="Envoyer", exact=True).click()
    expect(alice.get_by_text("Place tous les mots avant d'envoyer.")).to_be_visible()
    alice.get_by_role("button", name="suis – retirer").click()
    build_sentence(alice, ["suis", "à"])
    check_page(alice, "eleve-ordre")
    build_sentence(alice, ["l'école", "aujourd'hui"])
    alice.get_by_role("button", name="Envoyer", exact=True).click()
    see(alice, "Réponse envoyée")
    expect(alice.get_by_text("Je suis à l'école aujourd'hui")).to_be_visible()

    # Bob only uses the keyboard: every pick moves the focus to the next free word.
    bob.locator("[data-bank] button").first.focus()
    for _ in range(5):
        bob.keyboard.press("Enter")
    expect(bob.locator("[data-sentence] button")).to_have_count(5)
    bob.get_by_role("button", name="Envoyer", exact=True).click()
    see(bob, "Réponse envoyée")
    host.get_by_role("button", name="Fermer la question").click()
    see(alice, "Juste")
    see(bob, "Faux")
    see(chloe, "Pas de réponse")
    expect(host.get_by_text("Bonne réponse : Je suis à l'école aujourd'hui")).to_be_visible()
    check_page(host, "ecran-ordre-reponse")

    # Alice and Chloé share team 1, so its score is half of Alice's points.
    host.get_by_role("button", name="Voir le classement").click()
    first = host.locator('[data-screen="LEADERBOARD"] [data-ranking="teams"] li').first
    expect(first).to_contain_text("Équipe 1")
    expect(host.locator('[data-screen="LEADERBOARD"] [data-ranking="players"]')).to_be_hidden()
    expect(chloe.locator('[data-screen="leaderboard"]')).to_contain_text("Équipe 1 : 1re place")
    expect(chloe.locator("#standings .ranking__own")).to_contain_text("Équipe 1 (ton équipe)")
    check_page(host, "ecran-equipes-classement")
    check_page(chloe, "eleve-equipe-classement")
    host.get_by_role("button", name="Voir le podium").click()
    see(host, "Bravo à toutes et à tous !")
    expect(host.get_by_role("heading", name="Équipes")).to_be_visible()
    check_page(host, "ecran-equipes-podium")
    host.get_by_role("link", name="Voir le rapport").click()
    expect(host.get_by_role("rowheader", name="Équipe 2")).to_be_visible()
    check_page(host, "rapport-equipes")


def test_free_practice(
    contexts: list[BrowserContext], teacher: User, quiz: Quiz, order_question: Question
) -> None:
    page = contexts[1].new_page()
    page.goto("/")
    page.get_by_role("link", name="Entraînement libre").click()
    check_page(page, "entrainement-niveau")
    page.get_by_role("link", name="A1").click()
    check_page(page, "entrainement-choix")
    expect(page.get_by_text("4 questions disponibles")).to_be_visible()
    page.get_by_role("button", name="Commencer").click()
    for number in range(1, 5):
        expect(page.get_by_text(f"Question {number} sur 4")).to_be_visible()
        if page.locator("[data-word-order]").count():
            expect(page.get_by_role("img", name="Image test")).to_be_visible()
            page.get_by_role("button", name="Vérifier").click()
            expect(page.get_by_text("Place tous les mots.")).to_be_visible()
            build_sentence(page, ["Je", "suis", "à", "l'école", "aujourd'hui"])
            check_page(page, "entrainement-ordre")
            page.get_by_role("button", name="Vérifier").click()
            see(page, "Juste")
        elif page.get_by_label("Ta réponse").count():
            page.get_by_label("Ta réponse").fill("t")
            page.get_by_role("button", name="é", exact=True).click()
            check_page(page, "entrainement-texte")
            page.get_by_role("button", name="Vérifier").click()
            see(page, "Faux")
        else:
            check_page(page, "entrainement-choix-multiple")
            page.get_by_role("button", name="B Choix B", exact=True).click()
            see(page, "Juste")
        check_page(page, f"entrainement-resultat-{number}")
        page.get_by_role("button", name=re.compile("Question suivante|Voir le bilan")).click()
    see(page, "Bilan de ton entraînement")
    check_page(page, "entrainement-bilan")
    page.get_by_role("button", name="Refaire mes erreurs (1)").click()
    expect(page.get_by_text("Question 1 sur 1")).to_be_visible()


def test_game_and_practice_with_pictures(
    contexts: list[BrowserContext], admin_user: User, transactional_db: None
) -> None:
    host, alice, bob, visitor = (context.new_page() for context in contexts)
    create_references()
    load_pictures()
    names = ("tomate", "carotte", "banane", "pomme")
    pictures = [MediaFile.objects.get(name=name) for name in names]
    question = make_question(
        admin_user,
        status=Status.PUBLISHED,
        statement="Question test : la carotte",
        kind=Kind.QCM_IMAGE,
        choices=names,
        pictures=pictures,
        correct_choice=2,
        explanation="Explication test",
        time_limit=60,
    )
    sign_in(host, admin_user)
    host.goto(f"/questions/{question.pk}/")
    check_page(host, "question-images")
    host.goto(f"/questions/{question.pk}/modifier/")
    check_page(host, "question-images-modifier")
    expect(host.locator(".image-preview:visible")).to_have_count(4)
    host.goto("/questions/medias/")
    check_page(host, "mediatheque")

    host.goto(f"/quiz/{make_quiz(admin_user, question).pk}/lancer/")
    host.get_by_role("button", name="Lancer la partie").click()
    pin = host.locator(".lobby__pin").inner_text()[-7:]
    join(alice, pin, "Alice")
    join(bob, pin, "Bob")
    host.get_by_role("button", name="Commencer").click()
    see(alice, "Question test : la carotte")
    for page in (host, alice):
        drawings = page.locator(".answer__picture")
        expect(drawings).to_have_count(4)
        for drawing in drawings.all():
            assert drawing.evaluate("(image) => image.decode().then(() => image.width)") > 50
        # The question names one of them. No picture may do the same.
        assert "carotte" not in (drawings.nth(1).get_attribute("alt") or "")
        assert "carotte" not in (drawings.nth(1).get_attribute("src") or "")
    check_page(alice, "eleve-images")
    check_page(host, "ecran-images")
    right = alice.get_by_role("button", name="légume long et orange")
    reach_with_keyboard(alice, right)
    alice.keyboard.press("Enter")
    see(alice, "Réponse envoyée")
    check_page(alice, "eleve-images-envoyee")
    bob.get_by_role("button", name="fruit long, jaune et courbé").click()
    see(alice, "Juste")
    expect(alice.locator("#solution-picture img")).to_be_visible()
    check_page(alice, "eleve-images-resultat")
    expect(host.locator(".bar--correct .bar__picture")).to_be_visible()
    check_page(host, "ecran-images-reponse")

    visitor.goto("/entrainement/?niveau=A1")
    visitor.get_by_role("button", name="Commencer").click()
    check_page(visitor, "entrainement-images")
    visitor.get_by_role("button", name="légume long et orange").click()
    expect(visitor.get_by_role("heading", name="Juste")).to_be_visible()
    check_page(visitor, "entrainement-images-reponse")


def launch(host: Page, teacher: User, quiz: Quiz) -> str:
    sign_in(host, teacher)
    host.goto(f"/quiz/{quiz.pk}/lancer/")
    host.get_by_role("button", name="Lancer la partie").click()
    return host.locator(".lobby__pin").inner_text()[-7:]


def test_the_show(contexts: list[BrowserContext], teacher: User, transactional_db: None) -> None:
    """First letters, reactions, countdown, sounds, moves on the leaderboard and podium."""
    create_references()
    questions = [
        make_question(teacher, status=Status.PUBLISHED, statement=f"Question {n}", time_limit=60)
        for n in range(1, 4)
    ]
    host, alice, bob = (context.new_page() for context in contexts[:3])
    pin = launch(host, teacher, make_quiz(teacher, *questions))
    join(alice, pin, "Alice")
    join(bob, pin, "Bob")

    expect(host.locator('#players .tile[data-letter="B"]')).to_be_visible()
    expect(alice.locator('.live-header .tile[data-letter="A"]')).to_be_visible()
    # Sent again until one is seen: the big screen shows an emoji for a short time.
    alice.get_by_role("button", name="Bravo").click()
    expect(host.locator("#flying img")).to_be_attached()

    host.get_by_role("button", name="Couper le son").click()
    host.reload()
    expect(host.get_by_role("button", name="Remettre le son")).to_be_visible()
    host.get_by_role("button", name="Remettre le son").click()

    def play(number: int, *, right: Page, wrong: Page) -> None:
        see(right, "Prépare-toi !")
        see(host, "Prépare-toi !")
        expect(host.locator("#countdown")).to_have_text(re.compile("[123]"))
        expect(right.get_by_text(f"Question {number}", exact=True)).to_have_count(0)
        see(right, f"Question {number}")
        see(wrong, f"Question {number}")
        right.get_by_role("button", name="Choix B").click()
        wrong.get_by_role("button", name="Choix A").click()
        see(right, "Juste")
        expect(host.locator(".bar--correct strong")).to_have_text("1")
        host.get_by_role("button", name="Voir le classement").click()

    host.get_by_role("button", name="Commencer").click()
    play(1, right=alice, wrong=bob)
    expect(host.locator(".ranking__move")).to_have_count(0)
    host.get_by_role("button", name="Question suivante").click()
    play(2, right=alice, wrong=bob)
    host.get_by_role("button", name="Question suivante").click()
    # Bob needs more points than Alice to pass her.
    Player.objects.filter(nickname="Alice").update(score=10)
    play(3, right=bob, wrong=alice)
    rows = host.locator('[data-screen="LEADERBOARD"] [data-ranking="players"] li')
    expect(rows.first).to_contain_text("gagne 1 place")
    moving = "row => row.getAnimations().length + ' ' + getComputedStyle(row).transform"
    assert rows.first.evaluate(moving).startswith("1 matrix")
    expect(rows.last).to_contain_text("perd 1 place")
    # Each phone shows the same table, the own place and its move.
    expect(alice.locator('[data-screen="leaderboard"]')).to_contain_text("2e place sur 2")
    expect(alice.locator('[data-screen="leaderboard"]')).to_contain_text("pour gagner une place")
    expect(alice.locator("#move")).to_have_text("▼ Tu perds 1 place")
    expect(bob.locator("#move")).to_have_text("▲ Tu gagnes 1 place")
    for phone, name in ((alice, "Alice"), (bob, "Bob")):
        expect(phone.locator("#standings li")).to_have_count(2)
        expect(phone.locator("#standings .ranking__own")).to_contain_text(f"{name} (toi)")
        expect(phone.locator("#standings li").first).to_contain_text("gagne 1 place")
    expect(bob.locator('[data-screen="leaderboard"]')).to_contain_text("1re place sur 2")

    host.get_by_role("button", name="Voir le podium").click()
    see(host, "Bravo à toutes et à tous !")
    expect(host.locator("#podium .place")).to_have_count(2)
    expect(host.locator("#podium .place").first).to_contain_text("Bob")
    assert host.locator(".confetti i").count() == 120


def test_the_show_without_movement(
    browser: Browser, live_site: str, teacher: User, quiz: Quiz
) -> None:
    options: Any = {"base_url": live_site, "reduced_motion": "reduce"}
    host, alice = (browser.new_context(**options).new_page() for _ in range(2))
    pin = launch(host, teacher, quiz)
    join(alice, pin, "Alice")
    host.get_by_role("button", name="Commencer").click()
    see(alice, "Question test avec des choix")
    assert alice.evaluate("document.getAnimations().length") == 0
    alice.get_by_role("button", name="Choix B").click()
    see(alice, "Juste")
    expect(alice.locator('[data-field="points"]')).to_contain_text(re.compile(r"\+ [5-9]\d\d"))
    expect(alice.locator(".suspense:visible")).to_have_count(0)
    assert host.evaluate("document.getAnimations().length") == 0
    for page in (host, alice):
        page.context.close()
