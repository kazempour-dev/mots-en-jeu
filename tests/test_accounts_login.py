import re

import pytest
from django.core import mail
from django.test import Client

from apps.accounts.emails import background_sender
from apps.accounts.models import User
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db


def attempt(client: Client, email: str, password: str, address: str = "192.0.2.1") -> int:
    data = {"username": email, "password": password}
    return client.post("/connexion/", data, REMOTE_ADDR=address).status_code


def wait_for_reset_mails() -> None:
    # A single worker sends them in order, so this one runs after all the others.
    background_sender.submit(lambda: None).result(timeout=10)


def test_login_ignores_email_case(client: Client, teacher: User) -> None:
    assert attempt(client, "PROF@Example.test", PASSWORD) == 302
    assert client.get("/espace/").status_code == 200


def test_wrong_password_and_inactive_account_get_the_same_message(
    client: Client, teacher: User
) -> None:
    wrong = client.post("/connexion/", {"username": teacher.email, "password": "non"})
    User.objects.filter(pk=teacher.pk).update(is_active=False)
    inactive = client.post("/connexion/", {"username": teacher.email, "password": PASSWORD})
    for response in (wrong, inactive):
        assert "Adresse e-mail ou mot de passe incorrect." in response.content.decode()


def test_account_is_blocked_after_ten_failures(client: Client, teacher: User) -> None:
    for _ in range(10):
        assert attempt(client, teacher.email, "non") == 200
    assert attempt(client, teacher.email, PASSWORD) == 429
    # Another address is not affected, so nobody can lock a teacher out on purpose.
    assert attempt(client, teacher.email, PASSWORD, address="192.0.2.2") == 302


def test_successful_logins_from_one_school_are_never_limited(teacher: User) -> None:
    assert {attempt(Client(), teacher.email, PASSWORD) for _ in range(120)} == {302}


def test_address_is_blocked_after_a_hundred_failures(client: Client, teacher: User) -> None:
    for number in range(100):
        attempt(client, f"inconnu{number}@example.test", "non")
    assert attempt(client, teacher.email, PASSWORD) == 429


def test_login_does_not_redirect_to_another_site(client: Client, teacher: User) -> None:
    data = {"username": teacher.email, "password": PASSWORD, "next": "https://example.org/"}
    assert client.post("/connexion/", data).headers["Location"] == "/espace/"


def test_logout_requires_post(teacher_client: Client) -> None:
    assert teacher_client.get("/deconnexion/").status_code == 405
    assert teacher_client.post("/deconnexion/").status_code == 302
    assert teacher_client.get("/espace/").status_code == 302


def test_password_reset_works_once(client: Client, teacher: User) -> None:
    assert "Adresse e-mail</label>" in client.get("/mot-de-passe-oublie/").text
    client.post("/mot-de-passe-oublie/", {"email": teacher.email})
    wait_for_reset_mails()
    body = str(mail.outbox[0].body)
    match = re.search(r"http://testserver(/mot-de-passe-oublie/\S+)", body)
    assert match
    link = match[1]

    form_page = client.get(link, follow=True)
    form_url = form_page.redirect_chain[0][0]
    new = "Nouveau-secret-22"
    client.post(form_url, {"new_password1": new, "new_password2": new})

    assert attempt(client, teacher.email, new) == 302
    assert "a déjà été utilisé" in Client().get(link).content.decode()


def test_password_reset_does_not_reveal_accounts(client: Client, teacher: User) -> None:
    known = client.post("/mot-de-passe-oublie/", {"email": teacher.email})
    unknown = client.post("/mot-de-passe-oublie/", {"email": "inconnu@example.test"})
    assert known.headers["Location"] == unknown.headers["Location"]
    wait_for_reset_mails()
    assert len(mail.outbox) == 1


def test_password_reset_emails_are_limited(client: Client, teacher: User) -> None:
    for _ in range(5):
        response = client.post("/mot-de-passe-oublie/", {"email": teacher.email})
        assert response.status_code == 302
    wait_for_reset_mails()
    assert len(mail.outbox) == 3


def test_password_change_keeps_the_session(teacher_client: Client) -> None:
    new = "Nouveau-secret-22"
    response = teacher_client.post(
        "/espace/profil/mot-de-passe/",
        {"old_password": PASSWORD, "new_password1": new, "new_password2": new},
    )
    assert response.status_code == 302
    assert "Votre mot de passe est modifié." in teacher_client.get("/espace/profil/").text


def test_profile_changes_the_name_only(teacher_client: Client, teacher: User) -> None:
    teacher_client.post("/espace/profil/", {"name": "Nouveau Nom", "role": "admin"})
    teacher.refresh_from_db()
    assert (teacher.name, teacher.role) == ("Nouveau Nom", "teacher")
