import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from smtplib import SMTPException
from unittest.mock import patch

import pytest
from django.core import mail
from django.db import IntegrityError, connection, transaction
from django.test import Client
from django.utils import timezone

from apps.accounts import services
from apps.accounts.models import Invitation, Role, User
from apps.core.errors import BusinessError

pytestmark = pytest.mark.django_db

USERS_URL = "/administration/utilisateurs/"
NEW_ACCOUNT = {
    "name": "Nouvelle Prof",
    "password": "Mot-de-passe-neuf-1",
    "password_again": "Mot-de-passe-neuf-1",
}


def last_link() -> str:
    match = re.search(r"http://testserver(/invitation/\S+)", str(mail.outbox[-1].body))
    assert match
    return match[1]


def run_together(operations: list[Callable[[], object]]) -> list[object]:
    def run(operation: Callable[[], object]) -> object:
        try:
            return operation()
        except BusinessError as error:
            return error
        finally:
            connection.close()

    with ThreadPoolExecutor(len(operations)) as pool:
        return list(pool.map(run, operations))


def test_invited_teacher_creates_an_account(admin_client: Client, client: Client) -> None:
    admin_client.post(USERS_URL, {"email": "Nouvelle@Example.test", "role": "teacher"})
    link = last_link()

    assert "nouvelle@example.test" in client.get(link).text
    response = client.post(link, NEW_ACCOUNT, follow=True)

    assert "Bonjour Nouvelle Prof" in response.text
    user = User.objects.get(email="nouvelle@example.test")
    assert user.role == Role.TEACHER
    assert Client().get(link).status_code == 410


def test_token_is_not_stored_in_clear(admin_user: User) -> None:
    invitation = services.invite_user(email="a@example.test", role="teacher", invited_by=admin_user)
    assert invitation.token_hash not in last_link()


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"password_again": "autre"}, "Les deux mots de passe sont différents."),
        ({"password": "court", "password_again": "court"}, "trop court"),
        ({"name": ""}, "Ce champ est obligatoire."),
        ({"password": ""}, "Ce champ est obligatoire."),
    ],
)
def test_activation_errors_are_explained(
    admin_user: User, client: Client, changes: dict[str, str], message: str
) -> None:
    services.invite_user(email="a@example.test", role="teacher", invited_by=admin_user)
    assert message in client.post(last_link(), NEW_ACCOUNT | changes).text
    assert not User.objects.filter(email="a@example.test").exists()


def test_expired_invitation_is_refused(admin_user: User, client: Client) -> None:
    services.invite_user(email="a@example.test", role="teacher", invited_by=admin_user)
    Invitation.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert client.post(last_link(), NEW_ACCOUNT).status_code == 410


def test_resending_replaces_the_link(admin_client: Client, client: Client) -> None:
    admin_client.post(USERS_URL, {"email": "a@example.test", "role": "teacher"})
    old_link = last_link()
    invitation = Invitation.objects.get()
    admin_client.post(f"/administration/invitations/{invitation.pk}/renvoyer/")
    assert client.get(old_link).status_code == 410
    assert client.get(last_link()).status_code == 200


def test_cancelling_needs_confirmation(admin_client: Client, client: Client) -> None:
    admin_client.post(USERS_URL, {"email": "a@example.test", "role": "teacher"})
    url = f"/administration/invitations/{Invitation.objects.get().pk}/annuler/"

    assert "ne fonctionnera plus" in admin_client.get(url).text
    assert client.get(last_link()).status_code == 200
    admin_client.post(url)
    assert client.get(last_link()).status_code == 410
    assert "plus en attente" in admin_client.post(url, follow=True).text
    resend = url.replace("annuler", "renvoyer")
    assert "plus en attente" in admin_client.post(resend, follow=True).text


def test_duplicate_invitations_are_refused(admin_client: Client, teacher: User) -> None:
    existing = admin_client.post(USERS_URL, {"email": teacher.email.upper(), "role": "teacher"})
    assert "Un compte utilise déjà cette adresse e-mail." in existing.text

    admin_client.post(USERS_URL, {"email": "a@example.test", "role": "teacher"})
    again = admin_client.post(USERS_URL, {"email": "a@example.test", "role": "teacher"})
    assert "Une invitation est déjà en attente" in again.text
    assert Invitation.objects.count() == 1


def test_mail_failure_is_reported_and_can_be_retried(admin_client: Client) -> None:
    with patch("apps.accounts.emails.send_mail", side_effect=SMTPException):
        response = admin_client.post(
            USERS_URL, {"email": "a@example.test", "role": "teacher"}, follow=True
        )
    assert "l&#x27;e-mail n&#x27;est pas parti" in response.text
    assert "E-mail non envoyé" in response.text
    assert Invitation.objects.get().email_sent_at is None


def test_account_created_meanwhile_blocks_the_invitation(admin_user: User) -> None:
    services.invite_user(email="a@example.test", role="teacher", invited_by=admin_user)
    token = last_link().split("/")[2]
    User.objects.create_user("a@example.test", "Test")
    with pytest.raises(BusinessError):
        services.accept_invitation(token=token, name="Test", password="x")


def test_deactivated_teacher_loses_access_until_reactivated(
    admin_client: Client, teacher_client: Client, teacher: User
) -> None:
    url = f"{USERS_URL}{teacher.pk}/desactiver/"
    assert "ne pourra plus se connecter" in admin_client.get(url).text
    assert teacher_client.get("/espace/").status_code == 200
    admin_client.post(url)
    assert teacher_client.get("/espace/").status_code == 302
    admin_client.post(f"{USERS_URL}{teacher.pk}/reactiver/")
    assert teacher_client.get("/espace/").status_code == 200


def test_last_administrator_cannot_be_deactivated(admin_client: Client, admin_user: User) -> None:
    response = admin_client.post(f"{USERS_URL}{admin_user.pk}/desactiver/", follow=True)
    assert "dernier administrateur actif" in response.text
    admin_user.refresh_from_db()
    assert admin_user.is_active


@pytest.mark.django_db(transaction=True)
def test_two_administrators_cannot_remove_each_other_at_once(admin_user: User) -> None:
    other = User.objects.create_user("b@example.test", "B", role=Role.ADMIN)
    results = run_together(
        [
            lambda: services.deactivate_user(admin_user.pk),
            lambda: services.deactivate_user(other.pk),
        ]
    )
    assert sum(isinstance(result, BusinessError) for result in results) == 1
    assert User.objects.filter(is_active=True).count() == 1


@pytest.mark.django_db(transaction=True)
def test_invitation_accepted_twice_at_once_creates_one_account(admin_user: User) -> None:
    services.invite_user(email="a@example.test", role="teacher", invited_by=admin_user)
    token = last_link().split("/")[2]
    results = run_together(
        [lambda: services.accept_invitation(token=token, name="Test", password="x")] * 2
    )
    assert sum(isinstance(result, User) for result in results) == 1
    assert User.objects.filter(email="a@example.test").count() == 1


def test_database_refuses_upper_case_email(db: None) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create(email="Majuscule@example.test", name="Test")
