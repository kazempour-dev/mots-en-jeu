import re
import time

import pytest
from django.core import mail
from django.core.management import CommandError, call_command
from django.test import Client

from apps.accounts import two_steps
from apps.accounts.domain import totp
from apps.accounts.emails import background_sender
from apps.accounts.models import RecoveryCode, User
from tests.conftest import PASSWORD, TOTP_KEY, sign_in

pytestmark = pytest.mark.django_db

SETUP = "/espace/profil/deux-etapes/"
CODE = "/connexion/code/"


def current_code(key: str = TOTP_KEY, *, shift: int = 0) -> str:
    return totp.code_at(key, int(time.time()) // totp.PERIOD + shift)


def give_password(client: Client, user: User, address: str = "192.0.2.1", **data: str) -> str:
    data = {"username": user.email, "password": PASSWORD} | data
    response = client.post("/connexion/", data, REMOTE_ADDR=address)
    return response.headers.get("Location", str(response.status_code))


@pytest.mark.parametrize(
    ("moment", "code"),
    [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")],
)
def test_codes_follow_the_standard(moment: int, code: str) -> None:
    # The examples of RFC 6238, cut to six digits.
    key = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert totp.code_at(key, moment // 30) == code
    assert totp.find_period(key, code, now=moment + 25, after=0) == moment // 30
    assert totp.find_period(key, code, now=moment + 90, after=0) is None


def test_administrator_needs_the_code(client: Client, admin_user: User) -> None:
    assert give_password(client, admin_user, next="/administration/utilisateurs/") == CODE
    # The password alone opens nothing.
    for url in ("/espace/", "/administration/utilisateurs/", "/technique/", SETUP):
        assert client.get(url).status_code == 302
    assert "pas juste" in client.post(CODE, {"code": "000000"}).text
    code = current_code()
    response = client.post(CODE, {"code": f"{code[:3]} {code[3:]}"})
    assert response.headers["Location"] == "/administration/utilisateurs/"
    assert client.get("/technique/").status_code == 200

    # The same code never works twice.
    other = Client()
    give_password(other, admin_user)
    assert "déjà servi" in other.post(CODE, {"code": code}).text


def test_recovery_code_works_once(client: Client, admin_user: User) -> None:
    code = two_steps.renew_recovery_codes(admin_user.pk)[0]
    assert re.fullmatch(r"([a-z2-9]{4}-){3}[a-z2-9]{4}", code)
    assert not RecoveryCode.objects.filter(code_hash=code).exists()
    give_password(client, admin_user)
    assert client.post(CODE, {"code": code.upper().replace("-", " ")}).status_code == 302
    assert "restants\u00a0: 9" in client.get("/espace/profil/").text
    assert not two_steps.check_code(admin_user.pk, code)


def test_codes_cannot_be_guessed(client: Client, admin_user: User) -> None:
    give_password(client, admin_user)
    for _ in range(10):
        assert client.post(CODE, {"code": "000000"}).status_code == 200
    assert client.post(CODE, {"code": current_code()}).status_code == 429


def test_second_step_needs_the_first(client: Client, admin_user: User) -> None:
    assert client.post(CODE, {"code": current_code()}).headers["Location"] == "/connexion/"
    give_password(client, admin_user)
    admin_user.set_password("Autre-secret-99")
    admin_user.save()
    assert client.post(CODE, {"code": current_code()}).headers["Location"] == "/connexion/"


def test_new_administrator_must_set_it_up(client: Client, owner: User) -> None:
    two_steps.reset(owner.pk)
    assert give_password(client, owner) == "/espace/"
    for url in ("/espace/", "/questions/", "/technique/", "/administration/reglages/"):
        assert client.get(url).headers["Location"] == SETUP
    page = client.get(SETUP)
    assert "obligatoire" in page.text
    assert "no-store" in page.headers["Cache-Control"]
    owner.refresh_from_db()
    assert "pas juste" in client.post(SETUP, {"code": "000000"}).text
    shown = client.post(SETUP, {"code": current_code(owner.totp_key)}).text
    assert shown.count("<li><code>") == 10
    assert client.get("/administration/reglages/").status_code == 200


def test_older_session_does_not_escape_the_new_step(teacher: User) -> None:
    old, new = sign_in(teacher), Client()
    old.session.flush()
    old.force_login(teacher)
    new.force_login(teacher)
    new.get(SETUP)
    teacher.refresh_from_db()
    new.post(SETUP, {"code": current_code(teacher.totp_key)})
    assert new.get("/espace/").status_code == 200
    # The other browser only knew the password: it is signed out, and sees no key.
    assert old.get("/espace/").headers["Location"] == SETUP
    assert old.get(SETUP).headers["Location"] == "/connexion/"
    assert old.get("/espace/").headers["Location"].startswith("/connexion/")


def test_only_teachers_can_turn_it_off(
    admin_client: Client, admin_user: User, teacher: User
) -> None:
    teacher.totp_key = TOTP_KEY
    teacher.save()
    two_steps.enable(teacher.pk, current_code())
    url = f"{SETUP}desactiver/"
    for user, client in ((teacher, sign_in(teacher)), (admin_user, admin_client)):
        client.post(url, {"password": "faux"})
        user.refresh_from_db()
        assert user.two_steps_since
        client.post(url, {"password": PASSWORD})
        user.refresh_from_db()
    assert teacher.two_steps_since is None
    assert admin_user.two_steps_since


def test_command_lets_somebody_in_again(admin_user: User) -> None:
    call_command("reset_two_steps", "ADMIN@example.test")
    admin_user.refresh_from_db()
    assert (admin_user.totp_key, admin_user.two_steps_since) == ("", None)
    with pytest.raises(CommandError):
        call_command("reset_two_steps", "inconnu@example.test")


def test_message_after_a_login_from_a_new_browser(
    client: Client, admin_user: User, teacher: User
) -> None:
    def sent() -> int:
        background_sender.submit(lambda: None).result(timeout=10)
        return len(mail.outbox)

    give_password(client, teacher)
    assert sent() == 0
    client.post("/deconnexion/")
    for shift, expected in ((-1, 1), (0, 1)):
        give_password(client, admin_user)
        assert client.post(CODE, {"code": current_code(shift=shift)}).status_code == 302
        assert sent() == expected
        client.post("/deconnexion/")
    assert mail.outbox[0].to == [admin_user.email]
    assert "/mot-de-passe-oublie/" in str(mail.outbox[0].body)
    client.cookies["known_browser"] = "falsifié"
    give_password(client, admin_user)
    client.post(CODE, {"code": current_code(shift=1)})
    assert sent() == 2


def test_guesses_from_many_addresses_slow_down_only_strangers(teacher: User) -> None:
    known = Client()
    assert give_password(known, teacher) == "/espace/"
    known.post("/deconnexion/")
    for number in range(30):
        give_password(Client(), teacher, address=f"198.51.100.{number}", password="non")
    # One attempt now and then, for everybody together.
    assert give_password(Client(), teacher, address="203.0.113.1", password="non") == "200"
    assert give_password(Client(), teacher, address="203.0.113.2") == "429"
    # The browser of the teacher is not affected, whatever the attacker does.
    assert give_password(known, teacher, address="203.0.113.3") == "/espace/"
