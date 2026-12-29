"""Opening, confirming and closing an account, including by somebody hostile."""

import re
from datetime import timedelta
from typing import Any

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

from apps.accounts import registration
from apps.accounts.domain.disposable import is_disposable
from apps.accounts.domain.public_names import clean_public_name, public_name_problem
from apps.accounts.forms import RegistrationForm
from apps.accounts.models import EmailChange, Invitation, Registration, Role, User
from apps.accounts.views import registration as views
from apps.core.errors import BusinessError
from apps.core.models import BlockedWord, SiteSettings
from apps.core.ratelimit import RateLimit
from apps.core.selectors import get_site_settings
from tests.conftest import PASSWORD, sign_in

pytestmark = pytest.mark.django_db
EMAIL = "nouveau@example.test"


@pytest.fixture(autouse=True)
def _mail_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """The thread of the real sender would work outside the transaction of the test."""

    def submit(job: Any, *args: Any, **kwargs: Any) -> None:
        job(*args, **kwargs)

    monkeypatch.setattr("apps.accounts.emails.background_sender.submit", submit)


@pytest.fixture
def is_open(monkeypatch: pytest.MonkeyPatch) -> SiteSettings:
    # The tests type faster than anybody.
    monkeypatch.setattr(RegistrationForm, "MIN_SECONDS", -1)
    site = get_site_settings()
    site.registration_is_open = True
    site.save()
    return site


def filled(client: Client, **changes: str) -> dict[str, str]:
    page = client.get("/inscription/").text
    stamp = re.search(r'name="opened_at" value="([^"]+)"', page)
    assert stamp
    return {
        "public_name": "Nouvelle Plume",
        "email": EMAIL,
        "password": PASSWORD,
        "password_again": PASSWORD,
        "age": "on",
        "rules": "on",
        "opened_at": stamp[1],
    } | changes


def last_link() -> str:
    link = re.search(r"http\S+", str(mail.outbox[-1].body))
    assert link
    return "/" + link[0].split("/", 3)[3]


def test_registration_is_closed_by_default(client: Client) -> None:
    assert "fermées" in client.get("/inscription/").text
    client.post("/inscription/", {"email": EMAIL})
    with pytest.raises(BusinessError):
        registration.register(email=EMAIL, public_name="Plume", password=PASSWORD)
    assert not Registration.objects.exists()
    assert "Créer un compte" not in client.get("/connexion/").text


def test_only_the_owner_opens_the_registrations(admin_client: Client, owner_client: Client) -> None:
    url = "/administration/reglages/communaute/"
    data = {
        "registration_is_open": "on",
        "publishing_is_open": "on",
        "items_first_week": "3",
        "items_per_day": "10",
        "allowed_sites": "Fr.Wikipedia.org\nge.ch",
        "community_rules": "Règles",
    }
    admin_client.post(url, data)
    site = get_site_settings()
    assert not site.registration_is_open
    assert site.allowed_sites == "fr.wikipedia.org\nge.ch"
    owner_client.post(url, data)
    assert get_site_settings().registration_is_open
    assert "electure des règles" in owner_client.get("/administration/reglages/").text
    refused = owner_client.post(url, data | {"allowed_sites": "https://ge.ch"})
    assert "pas un nom de site" in refused.text


def test_new_contributor(client: Client, is_open: SiteSettings) -> None:
    sent = client.post("/inscription/", filled(client), follow=True)
    assert "Regardez vos e-mails" in sent.text
    # Nothing exists before the address is confirmed.
    assert not User.objects.exists()
    login = client.post("/connexion/", {"username": EMAIL, "password": PASSWORD})
    assert "incorrect" in login.text

    link = last_link()
    # A mail program that opens the link confirms nothing.
    assert "Nouvelle Plume" in client.get(link).text
    assert not User.objects.exists()
    assert "pas le mot de passe" in client.post(link, {"password": "Autre-mot-1"}).text
    page = client.post(link, {"password": PASSWORD}, follow=True)
    assert "Bienvenue, Nouvelle Plume" in page.text
    user = User.objects.get()
    assert (user.role, user.public_name) == (Role.CONTRIBUTOR, "Nouvelle Plume")
    assert user.community_since
    assert Client().get(link).status_code == 410
    # A more secure login is suggested, never required.
    assert page.redirect_chain[-1][0].startswith("/espace/profil/protection/")
    page = client.get("/espace/", follow=True)
    # Contributors see their space only.
    assert page.redirect_chain[-1][0] == "/communaute/"
    assert "/classes/" not in page.text
    assert Client().login(username=EMAIL, password=PASSWORD)


def test_the_same_answer_for_a_known_address(client: Client, is_open: SiteSettings) -> None:
    User.objects.create_user(EMAIL, "Déjà Là", PASSWORD)
    known = client.post("/inscription/", filled(client), follow=True)
    unknown = client.post("/inscription/", filled(client, email="autre@example.test"), follow=True)
    assert known.text == unknown.text
    assert known.redirect_chain == unknown.redirect_chain
    assert "a déjà un compte" in str(mail.outbox[0].body)
    assert Registration.objects.count() == 1


def test_nobody_opens_an_account_with_the_address_of_somebody_else(
    client: Client, is_open: SiteSettings
) -> None:
    """The victim opens the link, but does not know the password chosen by the attacker."""
    client.post(
        "/inscription/", filled(client, password="Pirate-pass-99", password_again="Pirate-pass-99")
    )
    link = last_link()
    assert "pas le mot de passe" in Client().post(link, {"password": PASSWORD}).text
    # The attacker cannot stop the real person either.
    client.post("/inscription/", filled(client, public_name="Vraie Personne"))
    Client().post(last_link(), {"password": PASSWORD})
    assert User.objects.get().public_name == "Vraie Personne"
    assert not Registration.objects.exists()


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"age": ""}, "16 ans"),
        ({"rules": ""}, "Lisez les règles"),
        ({"email": "x@mailinator.com"}, "temporaires"),
        ({"email": "x@eu.mailinator.com"}, "temporaires"),
        ({"public_name": "Administrateur"}, "réservé"),
        ({"public_name": "Modérateur 1"}, "réservé"),
        ({"public_name": "moi@example.ch"}, "accepté"),
        ({"public_name": "079 123 45 67 A"}, "accepté"),
        ({"public_name": "Gros zut"}, "accepté"),
        ({"public_name": "1234"}, "lettre"),
        ({"password": "abc", "password_again": "abc"}, "court"),
        ({"password_again": "Autre-chose-1"}, "différents"),
        ({"opened_at": "faux"}, "Rechargez"),
    ],
)
def test_refused_registration(
    client: Client, is_open: SiteSettings, changes: dict[str, str], message: str
) -> None:
    BlockedWord.objects.get_or_create(word="zut")
    page = client.post("/inscription/", filled(client, **changes))
    assert page.status_code == 200
    assert message in page.text
    assert not Registration.objects.exists()


def test_programs_are_refused(
    client: Client, is_open: SiteSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    trapped = client.post("/inscription/", filled(client, website="https://spam.test"), follow=True)
    assert "Regardez vos e-mails" in trapped.text
    monkeypatch.setattr(RegistrationForm, "MIN_SECONDS", 4)
    assert "très rapide" in client.post("/inscription/", filled(client)).text
    assert not Registration.objects.exists()
    assert not mail.outbox


def test_limits_of_registrations(
    client: Client, is_open: SiteSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    for _ in range(5):
        assert client.post("/inscription/", filled(client)).status_code == 302
    # Nobody can fill the mailbox of somebody else.
    assert len(mail.outbox) == 3
    monkeypatch.setattr(views, "REGISTER_PER_ADDRESS", RateLimit("test-r", 1, 60))
    codes = [client.post("/inscription/", filled(client)).status_code for _ in range(2)]
    assert codes == [302, 429]
    monkeypatch.setattr(views, "CONFIRM_PER_LINK", RateLimit("test-c", 1, 60))
    link = last_link()
    codes = [client.post(link, {"password": "Faux-pass-1"}).status_code for _ in range(2)]
    assert codes == [200, 429]


def test_unconfirmed_registrations_disappear(client: Client, is_open: SiteSettings) -> None:
    client.post("/inscription/", filled(client))
    link = last_link()
    Registration.objects.update(expires_at=timezone.now())
    assert client.get(link).status_code == 410
    registration.forget_unconfirmed()
    assert Registration.objects.count() == 1
    Registration.objects.update(created_at=timezone.now() - timedelta(days=7, minutes=1))
    registration.forget_unconfirmed()
    assert not Registration.objects.exists()


def test_two_people_with_the_same_public_name(client: Client, is_open: SiteSettings) -> None:
    client.post("/inscription/", filled(client))
    first = last_link()
    client.post("/inscription/", filled(client, email="deux@example.test"))
    second = last_link()
    Client().post(first, {"password": PASSWORD})
    Client().post(second, {"password": PASSWORD})
    names = set(User.objects.values_list("public_name", flat=True))
    assert names == {"Nouvelle Plume", "Nouvelle Plume 2"}
    refused = client.post("/inscription/", filled(client, email="trois@example.test"))
    assert "utilise déjà ce nom" in refused.text


def test_public_name_cannot_imitate() -> None:
    assert clean_public_name("Ad\u200bmin\u202e  A") == "Admin A"
    assert public_name_problem("Mots en jeu", blocked_words=[], site_name="Mots en jeu")
    assert public_name_problem("Ａｄｍｉｎ".casefold(), blocked_words=[]) is None
    # The full-width letters become ordinary ones first, then the name is refused.
    assert public_name_problem(clean_public_name("Ａｄｍｉｎ"), blocked_words=[])
    assert public_name_problem("Amina du 12", blocked_words=[]) is None


def test_ordinary_addresses_are_accepted() -> None:
    for domain in ("gmail.com", "edu.ge.ch", "bluewin.ch", "proton.me", "hotmail.com"):
        assert not is_disposable(f"x@{domain}")


# Changing the address


def test_new_address_needs_a_confirmation(contributor: User) -> None:
    client = sign_in(contributor)
    url = "/espace/profil/adresse/"
    assert "pas juste" in client.post(url, {"email": EMAIL, "password": "faux"}).text
    client.post(url, {"email": EMAIL, "password": PASSWORD})
    contributor.refresh_from_db()
    assert contributor.email != EMAIL
    link = last_link()
    # The link is worthless for another account.
    other = User.objects.create_user("o@example.test", "Autre", PASSWORD)
    assert sign_in(other).get(link).status_code == 410
    client.get(link)
    contributor.refresh_from_db()
    assert contributor.email != EMAIL
    client.post(link)
    contributor.refresh_from_db()
    assert contributor.email == EMAIL
    assert not EmailChange.objects.exists()
    client.get("/espace/profil/")


def test_address_of_somebody_else_is_not_revealed(contributor: User, teacher: User) -> None:
    client = sign_in(contributor)
    data = {"email": teacher.email, "password": PASSWORD}
    known = client.post("/espace/profil/adresse/", data, follow=True).text
    free = client.post(
        "/espace/profil/adresse/", {"email": EMAIL, "password": PASSWORD}, follow=True
    ).text
    token = re.compile(r'value="\w{64}"')
    assert token.sub("", known) == token.sub("", free)
    assert EmailChange.objects.count() == 1


# Closing


def test_contributor_closes_the_account(contributor: User) -> None:
    contributor.public_name, contributor.community_since = "Plume", timezone.now()
    contributor.save()
    former = contributor.email
    Invitation.objects.create(
        email=former, token_hash="x", expires_at=timezone.now(), cancelled_at=timezone.now()
    )
    client = sign_in(contributor)
    assert "pas juste" in client.post("/espace/profil/supprimer/", {"password": "faux"}).text
    client.post("/espace/profil/supprimer/", {"password": PASSWORD})
    contributor.refresh_from_db()
    assert contributor.community_name == "Compte supprimé"
    assert former not in str(User.objects.values().get())
    assert not Invitation.objects.exists()
    assert client.get("/espace/profil/").status_code == 302
    assert not Client().login(username=former, password=PASSWORD)


def test_who_may_erase_whom(owner: User, admin_user: User, teacher: User) -> None:
    owner_client, admin_client = sign_in(owner), sign_in(admin_user)
    for client, target in (
        (admin_client, owner),
        (owner_client, owner),
        (admin_client, admin_user),
    ):
        client.post(f"/administration/utilisateurs/{target.pk}/supprimer/")
        target.refresh_from_db()
        assert target.erased_at is None
    admin_client.post(f"/administration/utilisateurs/{teacher.pk}/supprimer/")
    teacher.refresh_from_db()
    assert teacher.erased_at
    assert "Compte supprimé" not in admin_client.get("/administration/utilisateurs/").text
    # Nothing brings an erased account back.
    admin_client.post(f"/administration/utilisateurs/{teacher.pk}/reactiver/")
    teacher.refresh_from_db()
    assert not teacher.is_active


def test_everybody_finds_the_registration(client: Client, contributor_client: Client) -> None:
    address = 'href="/inscription/"'
    for url in ("/", "/connexion/"):
        assert address not in client.get(url).text
    SiteSettings.objects.update(registration_is_open=True)
    for url, count in (("/", 2), ("/connexion/", 2), ("/entrainement/", 1)):
        assert client.get(url).text.count(address) == count
    assert "vous n'avez pas besoin de compte" in client.get("/inscription/").text
    assert address not in contributor_client.get("/").text
