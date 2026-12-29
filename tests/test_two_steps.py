import re
import time
from datetime import timedelta
from typing import Any

import pytest
from django.core import mail
from django.core.cache import cache
from django.core.mail import EmailMessage
from django.core.management import CommandError, call_command
from django.test import Client
from django.utils import timezone

from apps.accounts import email_codes, services, two_steps
from apps.accounts.domain import totp
from apps.accounts.domain.browser_names import describe_browser
from apps.accounts.emails import background_sender
from apps.accounts.models import (
    EmailCode,
    RecoveryCode,
    Role,
    TrustedDevice,
    TwoStepMethod,
    User,
)
from apps.core.errors import BusinessError
from tests.conftest import PASSWORD, TOTP_KEY, create_account, sign_in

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
    assert "scannez" not in page.text
    assert client.post(SETUP, {"password": PASSWORD}).headers["Location"] == SETUP
    client.get(SETUP)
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
    new.post(SETUP, {"method": "app", "password": PASSWORD})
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


# The email code and the devices that need no code


def sent_messages() -> list[EmailMessage]:
    background_sender.submit(lambda: None).result(timeout=10)
    return mail.outbox


def last_code() -> str:
    found = re.search(r"\b(\d{6})\b", str(sent_messages()[-1].body))
    assert found
    return found[1]


def start_email_codes(user: User) -> Client:
    """Switch the email code on, as a person does it."""
    client = sign_in(user)
    assert "Plus sûr" in client.get(SETUP).text
    refused = client.post(SETUP, {"method": "email", "password": "faux"})
    assert "pas juste" in refused.text
    assert not EmailCode.objects.exists()
    client.post(SETUP, {"method": "email", "password": PASSWORD})
    assert client.post(SETUP, {"code": last_code()}).text.count("<li><code>") == 10
    user.refresh_from_db()
    return client


def test_email_code_from_the_profile_to_the_login(teacher: User) -> None:
    start_email_codes(teacher)
    assert teacher.two_steps_method == TwoStepMethod.EMAIL
    assert "maintenant active" in str(sent_messages()[-1].body)
    EmailCode.objects.all().delete()

    client = Client()
    assert give_password(client, teacher) == CODE
    code = last_code()
    # Only the hash is stored, and the subject shows nothing on a locked phone.
    assert code not in EmailCode.objects.get().code_hash
    assert code not in mail.outbox[-1].subject
    page = client.get(CODE).text
    assert "adresse e-mail" in page
    assert "checked" not in page
    assert client.get("/espace/").status_code == 302
    assert client.post(CODE, {"code": code}).status_code == 302
    assert client.get("/espace/").status_code == 200
    # Used once.
    other = Client()
    give_password(other, teacher)
    assert "déjà servi" in other.post(CODE, {"code": code}).text


def test_email_code_expires_and_allows_five_tries(teacher: User) -> None:
    start_email_codes(teacher)
    for is_expired in (True, False):
        EmailCode.objects.all().delete()
        email_codes.send_code(teacher)
        code = last_code()
        wrong = f"{(int(code) + 1) % 1_000_000:06}"
        if is_expired:
            EmailCode.objects.update(expires_at=timezone.now())
        else:
            for _ in range(5):
                assert not two_steps.check_code(teacher.pk, wrong)
        assert not two_steps.check_code(teacher.pk, code)


def test_email_codes_are_sent_with_moderation(teacher: User) -> None:
    for number in range(9):
        EmailCode.objects.update(sent_at=timezone.now() - timedelta(minutes=2))
        if number < 8:
            email_codes.send_code(teacher)
            with pytest.raises(BusinessError, match="une minute"):
                email_codes.send_code(teacher)
        else:
            with pytest.raises(BusinessError, match="une heure"):
                email_codes.send_code(teacher)


def test_codes_are_never_logged(teacher: User, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("DEBUG")
    email_codes.send_code(teacher)
    code = last_code()
    two_steps.check_code(teacher.pk, code)
    assert code not in caplog.text


def test_administrators_keep_the_app(client: Client, admin_user: User, teacher: User) -> None:
    two_steps.reset(admin_user.pk)
    give_password(client, admin_user)
    client.post(SETUP, {"method": "email", "password": PASSWORD})
    assert "scannez" in client.get(SETUP).text
    with pytest.raises(BusinessError):
        two_steps.enable(admin_user.pk, "000000", TwoStepMethod.EMAIL)
    # A promoted teacher starts again with the app.
    start_email_codes(teacher)
    services.change_role(teacher.pk, Role.ADMIN, by=create_account(Role.OWNER))
    teacher.refresh_from_db()
    assert (teacher.two_steps_since, teacher.two_steps_method) == (None, TwoStepMethod.APP)


def login_with_code(client: Client, user: User, **data: str) -> None:
    EmailCode.objects.all().delete()
    assert give_password(client, user) == CODE
    assert client.post(CODE, {"code": last_code()} | data).status_code == 302


def test_a_remembered_device_needs_no_code(teacher: User) -> None:
    start_email_codes(teacher)
    forgetful, chosen = Client(), Client(headers={"user-agent": "X (Windows NT) Firefox/140"})
    login_with_code(forgetful, teacher)
    login_with_code(chosen, teacher, remember="on")
    cookie = chosen.cookies["trusted_device"]
    assert (cookie["httponly"], cookie["samesite"], cookie["max-age"]) == (True, "Lax", 2592000)
    assert TrustedDevice.objects.get().token_hash != cookie.value
    for client in (forgetful, chosen):
        client.post("/deconnexion/")
    assert give_password(forgetful, teacher) == CODE
    assert give_password(chosen, teacher) == "/espace/"
    # Another account on the same computer still needs its own code.
    page = chosen.get("/espace/profil/").text
    assert "Firefox sur Windows" in page
    chosen.post("/espace/profil/appareils/", {"device": TrustedDevice.objects.get().pk})
    chosen.post("/deconnexion/")
    assert give_password(chosen, teacher) == CODE


def test_a_device_is_forgotten_after_a_change(teacher: User, contributor: User) -> None:
    start_email_codes(teacher)
    for change in ("age", "password", "other"):
        cache.clear()
        client = Client()
        login_with_code(client, teacher, remember="on")
        client.post("/deconnexion/")
        if change == "age":
            TrustedDevice.objects.update(expires_at=timezone.now())
        elif change == "password":
            teacher.set_password(PASSWORD)
            teacher.save()
        else:
            # Somebody else cannot remove it.
            data = {"device": TrustedDevice.objects.latest("pk").pk}
            sign_in(contributor).post("/espace/profil/appareils/", data)
            assert give_password(client, teacher) == "/espace/"
            continue
        assert give_password(client, teacher) == CODE


def test_every_change_sends_a_message(
    teacher: User, django_capture_on_commit_callbacks: Any
) -> None:
    client = start_email_codes(teacher)
    for page, expected in (("codes/", "codes de secours"), ("desactiver/", "n'est plus active")):
        with django_capture_on_commit_callbacks(execute=True):
            client.post(SETUP + page, {"password": PASSWORD})
        assert expected in str(sent_messages()[-1].body)
    teacher.refresh_from_db()
    assert teacher.two_steps_since is None


def test_second_step_is_offered_once(client: Client, teacher: User) -> None:
    User.objects.update(two_steps_offered_at=None)
    address = give_password(client, teacher, next="/quiz/")
    assert address == "/espace/profil/protection/?next=%2Fquiz%2F"
    page = client.get(address).text
    assert "Plus tard" in page
    assert 'href="/quiz/"' in page
    assert "evil" not in client.get("/espace/profil/protection/?next=https://evil.test/").text
    client.post("/deconnexion/")
    assert give_password(client, teacher, next="/quiz/") == "/quiz/"


@pytest.mark.parametrize(
    ("agent", "name"),
    [
        ("Mozilla/5.0 (iPhone; like Mac OS X) Version/19 Safari/604", "Safari sur iPhone"),
        ("Mozilla/5.0 (Linux; Android 15) Chrome/140 Safari/537", "Chrome sur Android"),
        ("Mozilla/5.0 (Windows NT 10.0) Chrome/140 Safari/537 Edg/140", "Edge sur Windows"),
        ("curl/8", "Navigateur"),
    ],
)
def test_names_of_devices(agent: str, name: str) -> None:
    assert describe_browser(agent) == name
