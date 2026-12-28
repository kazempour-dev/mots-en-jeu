import pytest
from django.test import Client

from apps.accounts.models import Invitation, User
from apps.accounts.services import invite_user

pytestmark = pytest.mark.django_db

PUBLIC = [
    "/",
    "/confidentialite/",
    "/mentions-legales/",
    "/rejoindre/",
    "/entrainement/",
    "/connexion/",
    "/mot-de-passe-oublie/",
    "/mot-de-passe-oublie/envoye/",
    "/sources-et-licences/",
]
SIGNED_IN = [
    "/espace/",
    "/espace/profil/",
    "/aide/",
    "/aide/guide/",
    "/espace/profil/mot-de-passe/",
    "/quiz/",
    "/parties/",
    "/classes/",
    "/questions/",
    "/questions/nouvelle/",
    "/questions/nouvelle/qcm/",
    "/questions/nouvelle/ordre/",
    "/questions/signalements/",
    "/questions/medias/",
    "/questions/importer/",
    "/questions/importer/modele.csv",
]
ADMIN_ONLY = [
    "/administration/utilisateurs/",
    "/administration/reglages/",
    "/administration/reglages/services/",
    "/administration/themes/",
    "/administration/sources/",
]


@pytest.mark.parametrize("url", PUBLIC)
def test_public_pages_are_open(client: Client, url: str) -> None:
    response = client.get(url)
    assert response.status_code == 200
    assert "– Nom du site</title>" in response.text


@pytest.mark.parametrize("url", SIGNED_IN + ADMIN_ONLY)
def test_private_pages_ask_for_login(client: Client, url: str) -> None:
    assert client.get(url).headers["Location"] == f"/connexion/?next={url}"


@pytest.mark.parametrize("url", SIGNED_IN)
def test_teacher_pages(teacher_client: Client, url: str) -> None:
    assert teacher_client.get(url).status_code == 200


@pytest.mark.parametrize("url", ADMIN_ONLY)
def test_admin_pages(admin_client: Client, teacher_client: Client, url: str) -> None:
    assert admin_client.get(url).status_code == 200
    for method in (teacher_client.get, teacher_client.post):
        assert method(url).status_code == 403


def test_teacher_cannot_run_admin_actions(
    teacher_client: Client, client: Client, admin_user: User
) -> None:
    invitation = invite_user(email="a@example.test", role="teacher", invited_by=admin_user)
    actions = [
        f"/administration/utilisateurs/{admin_user.pk}/desactiver/",
        f"/administration/utilisateurs/{admin_user.pk}/reactiver/",
        f"/administration/invitations/{invitation.pk}/renvoyer/",
        f"/administration/invitations/{invitation.pk}/annuler/",
    ]
    for url in actions:
        assert teacher_client.post(url).status_code == 403
        assert client.post(url).status_code == 302
    assert User.objects.get(pk=admin_user.pk).is_active
    assert Invitation.objects.get().cancelled_at is None


def test_technical_admin_is_for_administrators(
    client: Client, teacher_client: Client, admin_client: Client, teacher: User
) -> None:
    assert client.get("/technique/", follow=True).redirect_chain[-1][0].startswith("/connexion/")
    assert teacher_client.get("/technique/", follow=True).status_code == 403
    assert admin_client.get("/technique/").status_code == 200
    assert admin_client.get(f"/technique/accounts/user/{teacher.pk}/change/").status_code == 200
    assert admin_client.get("/technique/accounts/user/add/").status_code == 403


def test_technical_login_cannot_be_used_to_sign_in(client: Client, admin_user: User) -> None:
    response = client.post("/technique/login/", {"username": admin_user.email, "password": "x"})
    assert response.headers["Location"].startswith("/connexion/")
