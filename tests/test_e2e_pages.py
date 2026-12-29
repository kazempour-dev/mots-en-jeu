"""Browser checks: accessibility, small screens and the invitation journey."""

import re
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from django.core import mail
from django.utils import timezone
from playwright.sync_api import Browser, FilePayload, Locator, Page, expect
from pytest_django import Settings
from pytest_django.live_server_helper import LiveServer

from apps.accounts.models import User
from apps.core.models import SiteSettings
from apps.questions.domain.drafts import Kind
from apps.questions.models import ImportJob, Status
from apps.questions.services.questions import report_error
from tests.browser import check_page, next_code, reach_with_keyboard, sign_in
from tests.conftest import PASSWORD
from tests.factories import create_references, make_csv, make_image, make_question, make_row

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

PUBLIC = [
    "/",
    "/connexion/",
    "/mot-de-passe-oublie/",
    "/mot-de-passe-oublie/envoye/",
    "/mot-de-passe-oublie/MQ/lien-invalide/",
    "/invitation/lien-invalide/",
    "/confidentialite/",
    "/mentions-legales/",
    "/communaute/regles/",
    "/inscription/",
    "/rejoindre/",
    "/entrainement/",
    "/sources-et-licences/",
    "/inconnu/",
]
PRIVATE = [
    "/espace/",
    "/espace/profil/",
    "/aide/",
    "/aide/guide/",
    "/espace/profil/mot-de-passe/",
    "/administration/utilisateurs/",
    "/administration/reglages/",
    "/administration/reglages/identite/",
    "/administration/reglages/services/",
    "/administration/reglages/textes/",
    "/administration/reglages/jeu/",
]


@pytest.fixture
def page(browser: Browser, live_server: LiveServer) -> Iterator[Page]:
    context = browser.new_context(base_url=live_server.url, viewport={"width": 320, "height": 640})
    page = context.new_page()
    problems: list[str] = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on(
        "console",
        lambda message: (
            problems.append(message.text) if "Content Security Policy" in message.text else None
        ),
    )
    yield page
    context.close()
    assert problems == []


def test_public_pages_are_accessible(page: Page) -> None:
    SiteSettings.objects.update_or_create(pk=1, defaults={"registration_is_open": True})
    for url in PUBLIC:
        page.goto(url)
        check_page(page, url.strip("/").replace("/", "-") or "accueil")


def test_private_pages_are_accessible(page: Page, admin_user: User) -> None:
    sign_in(page, admin_user)
    for url in PRIVATE:
        page.goto(url)
        check_page(page, url.strip("/").replace("/", "-"))


def test_errors_are_linked_to_their_field(page: Page) -> None:
    page.goto("/connexion/")
    page.get_by_role("button", name="Se connecter").click()
    field = page.get_by_label("Adresse e-mail")
    expect(field).to_have_attribute("aria-invalid", "true")
    expect(field).to_have_accessible_description("Ce champ est obligatoire.")
    check_page(page, "connexion-erreur")


def test_invitation_journey(
    page: Page, admin_user: User, live_server: LiveServer, settings: Settings
) -> None:
    settings.PUBLIC_BASE_URL = live_server.url
    sign_in(page, admin_user)
    page.goto("/administration/utilisateurs/")
    page.get_by_label("Adresse e-mail").fill("nouvelle@example.test")
    page.get_by_role("button", name="Envoyer l'invitation").click()
    expect(page.get_by_text("L'invitation est envoyée à")).to_be_visible()
    check_page(page, "invitation-envoyee")
    page.get_by_role("button", name="Se déconnecter").click()

    link = re.search(r"http\S+/invitation/\S+", str(mail.outbox[-1].body))
    assert link
    page.goto(link[0])
    check_page(page, "activation")
    page.get_by_label("Votre nom").fill("Nouvelle Prof")
    page.get_by_label("Mot de passe", exact=True).fill("Mot-de-passe-neuf-1")
    page.get_by_label("Confirmez le mot de passe").fill("Mot-de-passe-neuf-1")
    page.get_by_role("button", name="Activer mon compte").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Mieux protéger votre compte ?")
    check_page(page, "protection-proposee")
    page.get_by_role("link", name="Plus tard").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Bonjour Nouvelle Prof")
    expect(page.get_by_role("link", name="Utilisateurs")).to_have_count(0)


def test_two_step_login_is_set_up_and_used(page: Page, teacher: User) -> None:
    sign_in(page, teacher)
    page.goto("/espace/profil/")
    check_page(page, "profil-sans-deux-etapes")
    page.get_by_role("link", name="Activer").click()
    check_page(page, "deux-etapes-methode")
    page.get_by_label("Votre mot de passe").fill(PASSWORD)
    page.get_by_role("button", name="Continuer").click()
    check_page(page, "deux-etapes")
    code = next_code(teacher)
    page.get_by_label("Code", exact=True).fill(code)
    page.get_by_role("button", name="Activer").click()
    expect(page.locator(".recovery-codes li")).to_have_count(10)
    check_page(page, "codes-de-secours")
    recovery = page.locator(".recovery-codes li").first.inner_text()
    page.goto("/espace/profil/deux-etapes/codes/")
    check_page(page, "nouveaux-codes")
    page.get_by_role("button", name="Se déconnecter").click()

    page.goto("/connexion/")
    page.get_by_label("Adresse e-mail").fill(teacher.email)
    page.get_by_label("Mot de passe").fill(PASSWORD)
    page.get_by_role("button", name="Se connecter").click()
    check_page(page, "deuxieme-etape")
    page.get_by_label("Code").fill(recovery)
    page.get_by_role("button", name="Continuer").click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Bonjour")


def test_keyboard_reaches_the_content_first(page: Page) -> None:
    page.goto("/")
    page.keyboard.press("Tab")
    expect(page.get_by_role("link", name="Aller au contenu")).to_be_focused()


def test_import_journey(page: Page, admin_user: User) -> None:
    create_references()
    rows = [make_row(enonce=f"Question test {number}") for number in range(3)]
    sign_in(page, admin_user)
    page.goto("/questions/importer/")
    check_page(page, "import")
    page.get_by_label("Fichier CSV").set_input_files(
        {
            "name": "test.csv",
            "mimeType": "text/csv",
            "buffer": make_csv(*rows, make_row(niveau="C2"), rows[0]),
        }
    )
    page.get_by_role("button", name="Vérifier le fichier").click()
    expect(page.get_by_text("3 lignes valables")).to_be_visible()
    check_page(page, "import-apercu")
    page.get_by_label("Publier directement").check()
    page.get_by_role("button", name="Importer 3 questions").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Import terminé")
    check_page(page, "import-termine")

    page.get_by_role("link", name="Voir les questions").click()
    check_page(page, "banque")
    page.get_by_label("Toute la page").check()
    page.get_by_role("button", name="Archiver la sélection").click()
    expect(page.get_by_text("Questions archivées : 3.")).to_be_visible()


def test_question_pages_are_accessible(page: Page, admin_user: User) -> None:
    create_references()
    question = make_question(admin_user, explanation="Explication test")
    report_error(question, "Erreur test")
    sign_in(page, admin_user)
    urls = {
        f"/questions/{question.pk}/": "question",
        f"/questions/{question.pk}/modifier/": "question-modifier",
        "/questions/nouvelle/": "question-type",
        "/questions/nouvelle/ordre/": "question-ordre",
        "/questions/signalements/": "signalements",
        "/questions/medias/": "medias",
        "/administration/themes/": "themes",
        "/administration/sources/": "sources",
        f"/administration/sources/{question.source_id}/": "source",
        "/sources-et-licences/": "licences",
    }
    for url, name in urls.items():
        page.goto(url)
        check_page(page, name)

    page.goto(f"/questions/{question.pk}/modifier/")
    page.get_by_label("Énoncé").fill("Question en cours d'écriture")
    phone = page.get_by_role("region", name="Aperçu sur le téléphone")
    expect(phone).to_contain_text("Question en cours d'écriture")
    expect(phone).to_contain_text("Bonne réponse : B – Choix B")
    page.get_by_label("Bonne réponse").select_option(label="Choix 1")
    expect(phone).to_contain_text("Bonne réponse : A – Choix A")
    page.get_by_text("Plus d'options").click()
    check_page(page, "question-apercu")


def test_rare_pages_are_accessible(
    page: Page, admin_user: User, teacher: User, live_server: LiveServer
) -> None:
    page.goto("/connexion/")
    for _ in range(11):
        page.get_by_label("Adresse e-mail").fill("inconnue@example.test")
        page.get_by_label("Mot de passe").fill("non")
        page.get_by_role("button", name="Se connecter").click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Trop")
    check_page(page, "connexion-bloquee")

    sign_in(page, admin_user)
    page.goto(f"/administration/utilisateurs/{teacher.pk}/desactiver/")
    check_page(page, "confirmation")
    job = ImportJob.objects.create(user=admin_user, file_name="test.csv")
    ImportJob.objects.update(created_at=timezone.now() - timedelta(days=2))
    page.goto(f"/questions/importer/{job.pk}/")
    check_page(page, "import-expire")

    page.get_by_role("button", name="Se déconnecter").click()
    sign_in(page, teacher)
    page.goto("/administration/utilisateurs/")
    check_page(page, "acces-refuse")


def test_practice_with_the_keyboard_only(page: Page, teacher: User) -> None:
    create_references()
    words = ("Je", "suis", "ici")
    kinds: list[dict[str, Any]] = [
        {},
        {"kind": Kind.TEXTE, "choices": (), "correct_choice": None, "answers": ("été",)},
        {"kind": Kind.ORDRE, "choices": (), "correct_choice": None, "answers": words},
    ]
    for number, changes in enumerate(kinds, start=1):
        statement = f"Question test {number}"
        make_question(teacher, status=Status.PUBLISHED, statement=statement, **changes)

    def press(target: Locator) -> None:
        reach_with_keyboard(page, target)
        page.keyboard.press("Enter")

    page.goto("/entrainement/?niveau=A1")
    press(page.get_by_role("button", name="Commencer"))
    for _ in kinds:
        expect(page.get_by_role("heading", level=1)).to_be_visible()
        if page.locator("[data-word-order]").count():
            # The script enables the words once it is ready.
            expect(page.get_by_role("button", name="Je", exact=True)).to_be_enabled()
            for word in words:
                press(page.get_by_role("button", name=word, exact=True))
            press(page.get_by_role("button", name="Vérifier"))
        elif page.get_by_label("Ta réponse").count():
            reach_with_keyboard(page, page.get_by_label("Ta réponse"))
            page.keyboard.type("été")
            page.keyboard.press("Enter")
        else:
            press(page.get_by_role("button", name="B Choix B", exact=True))
        expect(page.get_by_text("Juste", exact=True)).to_be_visible()
        press(page.get_by_role("button", name=re.compile("Question suivante|Voir le bilan")))
    expect(page.get_by_role("heading", name="Bilan de ton entraînement")).to_be_visible()


def test_teacher_replaces_the_image_of_a_question(page: Page, teacher: User) -> None:
    create_references()
    question = make_question(teacher, private=True)
    sign_in(page, teacher)
    page.goto(f"/questions/{question.pk}/modifier/")
    preview = page.locator(".image-preview:visible")
    expect(preview).to_have_count(0)
    page.get_by_text("Ajouter ou remplacer l'image").click()
    photo = FilePayload(
        name="photo.jpg", mimeType="image/jpeg", buffer=make_image("JPEG", (800, 600))
    )
    page.get_by_label("Nouvelle image").set_input_files(photo)
    # The picture is visible at once, before anything is sent.
    expect(preview).to_have_attribute("src", re.compile("^data:image/jpeg"))
    page.get_by_label("Description de l'image").fill("Description test")
    page.get_by_role("button", name="Enregistrer", exact=True).click()
    expect(page.get_by_text("Dites d'où vient l'image.")).to_be_visible()
    check_page(page, "question-image-refusee")

    page.get_by_label("Nouvelle image").set_input_files(photo)
    page.get_by_label("Origine", exact=True).select_option(label="Je l'ai faite moi-même")
    check_page(page, "question-image-choisie")
    # The phone shows the new picture too.
    expect(page.locator("#phone .media__image")).to_have_attribute("src", re.compile("^data:"))
    page.get_by_role("button", name="Enregistrer", exact=True).click()
    expect(page.get_by_role("img", name="Description test")).to_be_visible()
