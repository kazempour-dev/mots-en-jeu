"""Follow the help page like a new teacher: only its words, and the names of the buttons.

The pictures of the help page come from here. After a change of the screens, run this test and
copy `test-results/aide/*.webp` to `static/img/aide/`.
"""

import io
import re
from pathlib import Path

import pytest
from PIL import Image
from playwright.sync_api import Browser, FrameLocator, Locator, Page, expect
from pytest_django import Settings

from apps.accounts.models import User
from apps.core.selectors import get_site_settings
from apps.games.models import Game, GameQuestion
from apps.questions.domain import csv_file
from apps.questions.models import Question, Source, Status, Topic
from apps.questions.services.imports import confirm_import, start_import
from apps.questions.services.pictures import load_pictures
from tests.browser import check_page, sign_in
from tests.factories import make_csv, make_question, make_row

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

PICTURES = Path("test-results/aide")
SAMPLE = Path("content/sample-questions.csv")
# The complete set is not in the public repository.
QUESTIONS = sorted(Path("content/questions").glob("*.csv")) or [SAMPLE]


@pytest.fixture
def bank(transactional_db: None, admin_user: User) -> None:
    """The real pictures and questions of the project."""
    files = [path.read_bytes() for path in QUESTIONS]
    rows = [row for data in files for row in csv_file.read_rows(csv_file.decode(data))]
    for name in {row.values["theme"] for row in rows}:
        Topic.objects.get_or_create(name=name)
    Source.objects.get_or_create(
        name="Création originale",
        is_original=True,
        defaults={"default_licence": "Licence test", "default_attribution": "Auteur test"},
    )
    site = get_site_settings()
    site.site_name = "Mots en jeu"
    site.save()
    load_pictures()
    for data in files:
        job = start_import(file_name="test.csv", data=data, user=admin_user)
        confirm_import(job.pk, user=admin_user, publish=True)
    assert Question.objects.count() == len(rows)
    if QUESTIONS == [SAMPLE]:
        # The lesson needs three questions about food.
        food = Topic.objects.get(name="Nourriture")
        for number in range(1, 4):
            make_question(admin_user, status=Status.PUBLISHED, statement=f"Question test {number}")
        Question.objects.filter(statement__startswith="Question test").update(topic=food)


def picture(page: Page, name: str, target: Locator | None = None) -> None:
    """Save a picture of the page for the help, or of one part of it."""
    # Colours and places are only final once elements have finished appearing.
    page.wait_for_timeout(700)
    data = (target or page).screenshot(animations="disabled")
    PICTURES.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(data)) as image:
        image.save(PICTURES / f"{name}.webp", quality=80, method=6)


def test_new_teacher_follows_the_help(
    browser: Browser, live_site: str, teacher: User, bank: None, settings: Settings
) -> None:
    # The pictures of the help show this address.
    settings.PUBLIC_BASE_URL = "https://mots-en-jeu.example"
    context = browser.new_context(
        base_url=live_site,
        viewport={"width": 1100, "height": 740},
        device_scale_factor=1.4,
        reduced_motion="reduce",
    )
    page = context.new_page()
    problems: list[str] = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on("console", lambda m: problems.append(m.text) if "Policy" in m.text else None)

    def click(name: str) -> None:
        page.get_by_role("button", name=name, exact=True).click()

    def open_menu(name: str) -> None:
        navigation = page.get_by_role("navigation", name="Navigation principale")
        navigation.get_by_role("link", name=name, exact=True).click()

    sign_in(page, teacher)
    expect(page.get_by_role("heading", name="Vos premiers pas")).to_be_visible()
    picture(page, "premiers-pas")
    page.get_by_role("link", name="Créer une classe").click()

    # 1. A class
    page.get_by_label("Nom").fill("Accueil 2")
    picture(page, "classe")
    click("Créer la classe")
    expect(page.get_by_role("link", name="Accueil 2", exact=True)).to_be_visible()

    # 2. A quiz
    open_menu("Quiz")
    page.get_by_role("link", name="Nouveau quiz").click()
    page.get_by_role("checkbox", name="A1 Je débute").check()
    page.get_by_role("checkbox", name="Nourriture").check()
    page.get_by_label("Nombre de questions", exact=True).fill("5")
    picture(page, "quiz-cartes")
    click("Créer le quiz")
    page.get_by_label("Titre").fill("A1 – Les bases")
    picture(page, "quiz-verifier")
    # The game below has three questions.
    questions = page.locator(".draft > li")
    for left in range(questions.count() - 1, 2, -1):
        click(f"Retirer la question {left + 1}")
        expect(questions).to_have_count(left)
    page.locator(".go").get_by_role("button", name="Enregistrer le quiz").click()
    expect(page.get_by_text("Le quiz est enregistré.")).to_be_visible()

    # 3. The test
    click("Tester ce quiz")
    screen = page.frame_locator('iframe[title="Le grand écran"]')
    phone = page.frame_locator('iframe[title="Le téléphone d\'un élève"]')
    screen.get_by_role("button", name="Commencer").click()
    expect(phone.locator('[data-screen="question"]')).to_be_visible(timeout=15000)
    expect(screen.locator('[data-screen="QUESTION_OPEN"]')).to_be_visible()
    page.evaluate("scrollTo(0, document.querySelector('.screens').offsetTop - 20)")
    picture(page, "essai")
    give_answer(phone)
    expect(phone.locator('[data-screen="result"]')).to_be_visible(timeout=15000)
    screen.get_by_role("button", name="Voir le classement").click()
    expect(phone.locator('[data-screen="leaderboard"]')).to_be_visible()
    check_page(page, "essai")
    page.set_viewport_size({"width": 1100, "height": 740})
    page.get_by_role("link", name="Terminer l'essai").click()
    open_menu("Parties")
    expect(page.get_by_text("Aucune partie terminée.")).to_be_visible()

    # 4. A real game
    open_menu("Tableau de bord")
    page.get_by_role("link", name="Lancer une partie").click()
    page.get_by_label("Classe (facultatif)").select_option(index=1)
    click("Lancer la partie")
    game = Game.objects.get(is_test=False)
    students = [browser.new_context(base_url=live_site).new_page() for _ in range(5)]
    names = ("Amina", "Léo", "Sofia", "Tigre bleu", "Yonas")
    for student, name in zip(students, names, strict=True):
        student.goto(f"/rejoindre/{game.pin}/")
        student.get_by_label("Ton nom de joueur").fill(name)
        student.get_by_role("button", name="Entrer dans la partie").click()
    expect(page.locator("#players li")).to_have_count(5)
    picture(page, "salon")
    click("Commencer")
    for number in range(3):
        for student in students:
            expect(student.locator('[data-screen="question"]')).to_be_visible(timeout=15000)
        question = game.questions.get(position=number + 1)
        for position, student in enumerate(students):
            # Some answers are right, for a report that looks like a real one.
            give_answer(student, question if position > number else None)
        page.get_by_role("button", name="Voir le classement").click(timeout=15000)
        click("Question suivante" if number < 2 else "Voir le podium")

    # 5. The report
    page.get_by_role("link", name="Voir le rapport").click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("A1 – Les bases")
    picture(page, "rapport")
    open_menu("Tableau de bord")
    expect(page.get_by_role("heading", name="Vos premiers pas")).to_have_count(0)

    # 6. One question
    page.get_by_role("link", name="Ajouter une question").click()
    page.get_by_role("link", name="Choix multiple").click()
    page.get_by_label("Niveau").select_option("A1")
    page.get_by_label("Thème").select_option(label="Nourriture")
    page.get_by_label("Énoncé").fill("Le matin, je ___ un café.")
    for number, text in enumerate(("bois", "buvez", "boivent"), start=1):
        page.get_by_label(re.compile(f"^Choix {number}")).fill(text)
    page.get_by_label("Bonne réponse").select_option(label="Choix 1")
    expect(page.get_by_role("region", name="Aperçu sur le téléphone")).to_contain_text("A – bois")
    page.get_by_label("Énoncé").scroll_into_view_if_needed()
    page.evaluate("scrollTo(0, document.querySelector('.with-preview').offsetTop + 160)")
    picture(page, "question")
    click("Enregistrer, prête à jouer")
    assert Question.objects.get(statement="Le matin, je ___ un café.").status == Status.PUBLISHED

    # 7. A file: the template, two more rows, one of them wrong
    open_menu("Questions")
    page.get_by_role("link", name="Importer", exact=True).click()
    with page.expect_download() as download:
        page.get_by_role("link", name="Télécharger le modèle").click()
    template = download.value.path().read_bytes()
    good = make_row(enonce="Nous ___ à Genève.", theme="Être et avoir", type="texte")
    good |= {"choix_1": "", "choix_2": "", "reponse": "sommes"}
    wrong = make_row(enonce="Je mange ___ pomme.", theme="Nouriture", niveau="A3")
    rows = make_csv(good, wrong).splitlines(keepends=True)[1:]
    filled = template + b"".join(rows)
    page.get_by_label("Fichier CSV").set_input_files(
        {"name": "mes-questions.csv", "mimeType": "text/csv", "buffer": filled}
    )
    click("Vérifier le fichier")
    expect(page.get_by_text("4 lignes d'exemple du modèle ignorées.")).to_be_visible()
    # Both problems of the row are shown together.
    expect(page.get_by_text("Voulez-vous dire « Nourriture » ?")).to_be_visible()
    expect(page.get_by_text("Écrivez A1, A2, B1, B2 ou C1.")).to_be_visible()
    page.evaluate("scrollTo(0, document.querySelector('.stepper').offsetTop - 90)")
    picture(page, "import")
    click("Importer 1 question")
    page.get_by_role("link", name="Relire mes questions").click()
    page.get_by_label("Toute la page").check()
    click("Rendre prêtes à jouer")
    published = Question.objects.filter(status=Status.PUBLISHED)
    assert published.filter(statement="Nous ___ à Genève.").exists()

    # The guide must fit on one sheet.
    open_menu("Aide")
    check_page(page, "aide")
    page.set_viewport_size({"width": 1100, "height": 740})
    page.get_by_role("link", name="Guide d'une page à imprimer").click()
    expect(page.get_by_role("button", name="Imprimer")).to_be_visible()
    pdf = page.pdf(prefer_css_page_size=True, print_background=True)
    (PICTURES / "guide.pdf").write_bytes(pdf)
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 1
    assert problems == []


def give_answer(page: Page | FrameLocator, right: GameQuestion | None = None) -> None:
    """Answer the question on screen: the first possible answer, or the right one."""
    screen = page.locator('[data-screen="question"]')
    choices = screen.locator("#choices button")
    if choices.count():
        choices.nth(right.correct_choice - 1 if right and right.correct_choice else 0).click()
        return
    if screen.locator("#text-form").is_visible():
        screen.get_by_label("Ta réponse").fill(right.accepted_answers[0] if right else "je")
    else:
        words = screen.get_by_role("group", name="Mots à placer").locator("button:enabled")
        for word in right.accepted_answers if right else words.all_inner_texts():
            words.get_by_text(word, exact=True).first.click()
    screen.get_by_role("button", name="Envoyer").click()
