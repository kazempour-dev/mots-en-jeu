from datetime import date, timedelta
from hashlib import sha256
from importlib import import_module
from types import SimpleNamespace
from typing import Any

import pytest
from django.apps import apps as django_apps
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.db import IntegrityError, transaction
from django.http import HttpRequest
from django.test import Client, RequestFactory
from django.utils import timezone
from pytest_django import DjangoAssertNumQueries, Settings

from apps.accounts.models import User
from apps.core.legal_changes import change_sentences
from apps.core.legal_defaults import PRIVACY_POLICY
from apps.core.models import SiteSettings
from apps.core.ratelimit import RateLimit, client_address, is_exceeded, record_attempt
from apps.core.selectors import get_site_settings, list_blocked_words
from apps.core.templatetags.french import pluriel, trous
from apps.core.templatetags.legal import legal_text
from config import env

SETTINGS_URL = "/administration/reglages/"


FORMS: dict[str, dict[str, Any]] = {
    "identite": {
        "site_name": "Site test",
        "responsible_name": "Responsable Test",
        "contact_email": "contact@example.test",
        "source_code_url": "code.example.test/site",
    },
    "services": {
        "host_name": "Hébergeur Test",
        "host_address": "Rue Test 1, 1200 Ville, Pays A",
        "server_country": "Pays B",
        "mail_service_name": "Service Test",
        "mail_service_country": "Pays C",
    },
    "textes": {
        "legal_notice": "Hébergé par {hebergeur}",
        "privacy_policy": "Gardé {jours} jours. {serveur} {service_email}",
        "legal_texts_reviewed": "on",
    },
    "jeu": {
        "weight_base": 600,
        "weight_speed": 250,
        "weight_accuracy": 150,
        "nickname_retention_days": 12,
        "blocked_words": "",
    },
}


def save(client: Client, section: str, **changes: Any) -> str:
    url = f"{SETTINGS_URL}{section}/"
    return client.post(url, FORMS[section] | changes, follow=True).text


def read(client: Client, url: str) -> str:
    """The page with ordinary spaces, easier to compare."""
    return client.get(url).text.replace("\N{NO-BREAK SPACE}", " ")


def test_administrator_completes_the_site_alone(
    admin_client: Client, client: Client, admin_user: User
) -> None:
    page = admin_client.get(SETTINGS_URL).text
    assert "Il manque des informations." in page
    for name in ("Nom du site", "Adresse de contact", "Nom de l'hébergeur", "Relecture par une"):
        assert f"<li>{name}" in page.replace("&#x27;", "'")
    assert "Projet de texte" in read(client, "/confidentialite/")

    for section in FORMS:
        assert "les changements sont enregistrés." in save(admin_client, section)
    page = admin_client.get(SETTINGS_URL).text
    assert "Tout est rempli." in page
    assert "À compléter</span>" not in page
    assert get_site_settings().updated_by == admin_user

    page = read(client, "/confidentialite/")
    assert "– Site test</title>" in page
    assert "Gardé 12 jours" in page
    assert "Hébergeur Test. Pays où se trouve le serveur : Pays B." in page
    assert "Service Test (Pays C)" in page
    assert "contact@example.test" in page
    assert 'href="https://code.example.test/site"' in page
    assert "Projet de texte" not in page
    page = read(client, "/mentions-legales/")
    assert "<p>Rue Test 1, 1200 Ville, Pays A</p>" in page
    assert "À compléter" not in page


def test_a_section_changes_only_its_own_fields(admin_client: Client) -> None:
    before = get_site_settings()
    save(admin_client, "services", site_name="Autre nom", weight_base=1)
    after = get_site_settings()
    assert (after.site_name, after.weight_base) == (before.site_name, before.weight_base)
    assert after.host_name == "Hébergeur Test"
    assert admin_client.get(f"{SETTINGS_URL}inconnu/").status_code == 404


@pytest.mark.parametrize(
    ("section", "changes", "message"),
    [
        ("jeu", {"weight_base": 601}, "Les trois valeurs de score doivent totaliser 1000."),
        ("jeu", {"nickname_retention_days": 0}, "supérieure ou égale à 1"),
        ("jeu", {"blocked_words": "x" * 41}, "Un mot ne peut pas dépasser 40 caractères"),
        ("identite", {"site_name": ""}, "Ce champ est obligatoire."),
        ("identite", {"source_code_url": ""}, "Ce champ est obligatoire."),
        ("identite", {"source_code_url": "javascript:alert(1)"}, "URL valide"),
    ],
)
def test_invalid_settings_are_refused(
    admin_client: Client, section: str, changes: dict[str, Any], message: str
) -> None:
    assert message in save(admin_client, section, **changes)
    site = get_site_settings()
    assert (site.site_name, site.nickname_retention_days) == ("Nom du site", 30)


def test_blocked_words_are_replaced(admin_client: Client) -> None:
    save(admin_client, "jeu", blocked_words="Mot  Un\nmot un\n\ndeux")
    assert list_blocked_words() == ["deux", "mot un"]
    save(admin_client, "jeu", blocked_words="deux\ntrois")
    assert list_blocked_words() == ["deux", "trois"]
    assert "deux\ntrois</textarea>" in admin_client.get(f"{SETTINGS_URL}jeu/").text
    save(admin_client, "identite")
    assert list_blocked_words() == ["deux", "trois"]


def test_administrator_tests_the_emails(
    admin_client: Client, admin_user: User, mailoutbox: list[Any], monkeypatch: Any
) -> None:
    url = f"{SETTINGS_URL}e-mail-de-test/"
    assert "est parti vers" in admin_client.post(url, follow=True).text
    assert [message.to for message in mailoutbox] == [[admin_user.email]]

    def broken(**kwargs: Any) -> None:
        raise ConnectionRefusedError

    monkeypatch.setattr("apps.core.services.send_mail", broken)
    assert "L&#x27;e-mail n&#x27;est pas parti." in admin_client.post(url, follow=True).text


def test_only_administrators_change_the_site(teacher_client: Client) -> None:
    for section in FORMS:
        assert teacher_client.get(f"{SETTINGS_URL}{section}/").status_code == 403
    assert teacher_client.post(f"{SETTINGS_URL}e-mail-de-test/").status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("changes", [{"pk": 2}, {"pk": 1, "weight_base": 700}])
def test_database_protects_settings(changes: dict[str, int]) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        SiteSettings.objects.create(**changes)


@pytest.mark.django_db
def test_the_person_in_charge_is_on_the_legal_pages_and_in_the_footer(client: Client) -> None:
    for url in ("/mentions-legales/", "/confidentialite/"):
        assert "[À compléter : nom du responsable du site]" in read(client, url)
        assert "[À compléter : adresse e-mail publique]" in read(client, url)
    site = get_site_settings()
    site.responsible_name = "Responsable Test"
    site.contact_email = "contact@example.test"
    site.save()
    for url in ("/", "/mentions-legales/", "/confidentialite/"):
        page = client.get(url).text
        assert f"© {timezone.localdate().year} Nom du site · Créé à Genève par" in page
        assert '<a href="https://kazempour.dev" rel="noopener">Hossein Kazempour</a>' in page
        assert 'href="mailto:contact@example.test"' in page
    assert "<p>Responsable Test</p>" in read(client, "/confidentialite/")
    notice = read(client, "/mentions-legales/")
    assert notice.count("<h2>Éditeur et responsable du site</h2>") == 1
    assert "<p>Conception et développement : Hossein Kazempour</p>" in notice
    assert "<h2>Hébergement</h2>" in notice
    # In the section of the editor and in the footer, without a section of its own.
    assert notice.count('href="mailto:contact@example.test"') == 2
    assert "<h2>Contact</h2>" not in notice


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("former", "name", "is_reviewed"),
    [
        ("HOSSEIN KAZEMPOUR", "Hossein Kazempour, Genève", True),
        ("École Test", "École Test", False),
    ],
)
def test_the_original_site_names_its_editor(former: str, name: str, is_reviewed: bool) -> None:
    migration = import_module("apps.core.migrations.0005_editor_of_the_site")
    site = get_site_settings()
    site.legal_notice = migration.FORMER_SECTIONS + "\n## Hébergement\n{hebergeur}"
    site.responsible_name = former
    site.save()
    migration.name_the_editor(django_apps, None)
    site.refresh_from_db()
    assert site.legal_notice == migration.NEW_SECTION + "\n## Hébergement\n{hebergeur}"
    assert (site.responsible_name, site.legal_texts_reviewed) == (name, is_reviewed)


@pytest.mark.django_db
def test_former_legal_texts_are_replaced_only_when_untouched() -> None:
    migration = import_module("apps.core.migrations.0002_responsible_and_legal_texts")
    site = get_site_settings()
    site.legal_notice, site.privacy_policy = "Texte test", "Autre texte"
    site.save()
    migration.replace_untouched_texts(django_apps, None)
    site.refresh_from_db()
    assert (site.legal_notice, site.privacy_policy) == ("Texte test", "Autre texte")


def test_the_date_changes_only_with_the_text_that_visitors_read(
    admin_client: Client, client: Client
) -> None:
    long_ago = date(2020, 3, 1)
    dates = {"legal_notice_changed_on": long_ago, "privacy_policy_changed_on": long_ago}
    save(admin_client, "textes")
    save(admin_client, "jeu")
    SiteSettings.objects.update(**dates)

    # Another line ending or a setting that no text names is not a new version.
    save(admin_client, "textes", privacy_policy=FORMS["textes"]["privacy_policy"] + "\r\n")
    save(admin_client, "identite")
    site = get_site_settings()
    assert {name: getattr(site, name) for name in dates} == dates
    page = read(client, "/confidentialite/")
    assert 'Dernière mise à jour : <time datetime="2020-03-01">1 mars 2020</time>' in page

    # The policy names the number of days, the notice does not.
    save(admin_client, "jeu", nickname_retention_days=13)
    site = get_site_settings()
    assert site.privacy_policy_changed_on == timezone.localdate()
    assert site.legal_notice_changed_on == long_ago


@pytest.mark.django_db
@pytest.mark.parametrize("is_untouched", [True, False])
def test_the_two_privacy_texts_become_one(
    is_untouched: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    migration = import_module("apps.core.migrations.0008_one_privacy_text")
    saved: list[str] = []
    accounts = f"## Comptes\n{migration.ABOUT_THE_ORDER}Suite"
    site = SimpleNamespace(
        privacy_policy="Texte test\r\n",
        community_privacy=accounts,
        updated_at=timezone.now() - timedelta(days=40),
        save=lambda update_fields: saved.extend(update_fields),
    )
    if is_untouched:
        for name, text in (("FORMER_POLICY", "Texte test"), ("FORMER_ACCOUNTS", accounts)):
            monkeypatch.setattr(migration, name, sha256(text.encode()).hexdigest())
    model = SimpleNamespace(objects=SimpleNamespace(all=lambda: [site]))
    migration.merge_the_texts(SimpleNamespace(get_model=lambda *names: model), None)
    expected = PRIVACY_POLICY if is_untouched else "Texte test\n\n## Comptes\nSuite"
    assert site.privacy_policy == expected
    assert site.legal_notice_changed_on == timezone.localdate() - timedelta(days=40)
    assert saved == ["privacy_policy", "legal_notice_changed_on"]


@pytest.mark.django_db
def test_former_gaps_of_the_texts_use_the_new_fields() -> None:
    migration = import_module("apps.core.migrations.0003_hosting_and_source_code")
    site = get_site_settings()
    site.privacy_policy = "Texte test [À compléter : nom et pays du service d'e-mail]"
    site.save()
    migration.use_the_new_fields(django_apps, None)
    site.refresh_from_db()
    assert site.privacy_policy == "Texte test {service_email}"


def test_legal_text_keeps_french_signs_with_their_word() -> None:
    html = legal_text("## Et toi ?\nLis « ceci » : https://a.example.test/b?c=1.")
    assert "Et toi\N{NO-BREAK SPACE}?</h2>" in html
    assert "«\N{NO-BREAK SPACE}ceci\N{NO-BREAK SPACE}»\N{NO-BREAK SPACE}: <a" in html
    assert 'href="https://a.example.test/b?c=1"' in html


def test_legal_text_is_escaped() -> None:
    html = legal_text("## Titre\n\n<script>alert(1)</script>")
    assert html == "<h2>Titre</h2>\n<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>"


@pytest.mark.django_db
def test_security_headers(client: Client) -> None:
    headers = client.get("/").headers
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert "unsafe" not in headers["Content-Security-Policy"]
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.django_db
def test_error_pages_are_in_french(client: Client) -> None:
    missing = client.get("/inconnu/")
    assert (missing.status_code, "Page introuvable" in missing.text) == (404, True)
    assert "Navigation principale" in missing.text
    strict = Client(enforce_csrf_checks=True)
    refused = strict.post("/connexion/", {})
    assert (refused.status_code, "Formulaire expiré" in refused.text) == (403, True)


def test_server_error_page_needs_no_database(
    client: Client, django_assert_num_queries: DjangoAssertNumQueries, monkeypatch: Any, db: None
) -> None:
    def broken(request: HttpRequest, template: str) -> None:
        raise RuntimeError

    monkeypatch.setattr("apps.core.views.render", broken)
    client.raise_request_exception = False
    with django_assert_num_queries(0):
        response = client.get("/")
    assert response.status_code == 500
    assert "Une erreur est survenue" in response.text


def test_rate_limit_counts_each_identity_separately() -> None:
    limit = RateLimit("test", 2, 60)
    record_attempt(limit, "a")
    assert not is_exceeded(limit, "a")
    record_attempt(limit, "a")
    assert is_exceeded(limit, "a")
    assert not is_exceeded(limit, "b")


def test_rate_limit_survives_a_window_that_ends_meanwhile(monkeypatch: Any) -> None:
    limit = RateLimit("test", 1, 60)
    monkeypatch.setattr(cache, "add", lambda *args: False)
    record_attempt(limit, "a")
    assert is_exceeded(limit, "a")


@pytest.mark.parametrize(
    ("proxies", "forwarded", "expected"),
    [
        (0, "203.0.113.9", "192.0.2.1"),
        (1, "forged, 203.0.113.9", "203.0.113.9"),
        (2, "forged, 203.0.113.9, 10.0.0.1", "203.0.113.9"),
        (2, "203.0.113.9", "192.0.2.1"),
    ],
)
def test_client_address_ignores_forged_values(
    settings: Settings, proxies: int, forwarded: str, expected: str
) -> None:
    settings.TRUSTED_PROXY_COUNT = proxies
    request = RequestFactory().get("/", REMOTE_ADDR="192.0.2.1", HTTP_X_FORWARDED_FOR=forwarded)
    assert client_address(request) == expected


def test_environment_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VALUE_TEST", "Yes")
    monkeypatch.delenv("ABSENT_TEST", raising=False)
    assert env.boolean("VALUE_TEST", False)
    assert env.boolean("ABSENT_TEST", True)
    assert env.optional("ABSENT_TEST", "x") == "x"
    with pytest.raises(ImproperlyConfigured):
        env.required("ABSENT_TEST")


def test_zero_is_singular_in_french() -> None:
    assert [pluriel(count) for count in (0, 1, 2)] == ["", "", "s"]
    assert pluriel(2, "a,ont") == "ont"


def test_missing_words_are_drawn_and_the_text_is_escaped() -> None:
    html = trous("<b>Nous</b> ___ ici.")
    assert html.startswith("&lt;b&gt;Nous&lt;/b&gt; <span")
    assert "___" not in html


@pytest.mark.django_db
def test_the_privacy_text_forgets_the_avatars_and_keeps_the_rest() -> None:
    migration = import_module("apps.core.migrations.0004_no_more_avatars")
    site = get_site_settings()
    site.privacy_policy = "Texte test : le pseudonyme et ton avatar au grand écran."
    site.save()
    migration.forget_the_avatars(django_apps, None)
    site.refresh_from_db()
    assert site.privacy_policy == "Texte test : le pseudonyme au grand écran."


@pytest.mark.django_db
def test_legal_changes_reach_the_stored_text_but_spare_what_was_rewritten() -> None:
    changes = (("Ancienne phrase.", "Nouvelle phrase."),)
    get_site_settings()
    long_ago = date(2020, 1, 1)
    for text, expected, changed_on in (
        ("Début.\r\nAncienne phrase.\r\nFin.", "Début.\nNouvelle phrase.\nFin.", None),
        ("Texte de l'école.\r\n", "Texte de l'école.\r\n", long_ago),
    ):
        SiteSettings.objects.update(privacy_policy=text, privacy_policy_changed_on=long_ago)
        change_sentences(django_apps, "privacy_policy", changes)
        site = SiteSettings.objects.get()
        assert site.privacy_policy == expected
        assert site.privacy_policy_changed_on == (changed_on or timezone.localdate())
