"""Every form of the site, found by following the links, with values that nobody should send."""

from collections import deque
from collections.abc import Iterator
from datetime import timedelta
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

import pytest
from django.db import transaction
from django.test import Client
from django.urls import resolve
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.accounts.services import invite_user
from apps.classrooms.models import Classroom
from apps.community.models import SeriousReport
from apps.community.services import moderation, writing
from apps.community.services.writing import Writing
from apps.core.selectors import get_site_settings
from apps.games.domain.states import Action
from apps.questions.domain.drafts import Kind
from apps.questions.models import Question, Status, Topic
from apps.questions.services.questions import report_error
from tests.conftest import create_account, sign_in
from tests.factories import (
    add_file,
    add_player,
    create_references,
    make_draft,
    make_game,
    make_image,
    make_question,
    picture_question,
)
from tests.test_game_services import command

pytestmark = pytest.mark.django_db

HOSTILE = (
    "",
    " \t\n ",
    "\0",
    "-1",
    "0",
    "9" * 40,
    "1.5",
    "<script>alert(1)</script>",
    "' OR 1=1 --",
    "é" * 6000,
    "\U0001f34e\u202e\u200b",
    "2026-13-45",
    "../../etc/passwd",
)
# Enough for one field at a time, which makes many more requests.
ALONE = ("", "9" * 40, "é" * 6000, "\U0001f34e\u202e\u200b")
# The page changes at each visit, or leaves the site.
SKIPPED = {"accounts:logout"}


class Page(HTMLParser):
    """The links and the forms of a page, as a browser understands them."""

    def __init__(self, address: str, text: str) -> None:
        super().__init__()
        self.address = address
        self.links: set[str] = set()
        self.forms: list[dict[str, Any]] = []
        self.outside: dict[str, dict[str, str]] = {}
        self._form: dict[str, Any] | None = None
        self._select = self._textarea = ""
        self.feed(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = {name: value or "" for name, value in attrs}
        name = found.get("name", "")
        if tag == "a" and "href" in found:
            self.links.add(urljoin(self.address, found["href"]).partition("#")[0])
        elif tag == "form":
            action = urljoin(self.address, found.get("action") or self.address)
            self._form = {"action": action, "method": found.get("method", "get"), "fields": {}}
            self.forms.append(self._form)
        elif self._form is not None and name:
            fields = self._form["fields"]
            if tag == "input" and found.get("type") in ("checkbox", "radio"):
                if "checked" in found or name not in fields:
                    fields[name] = found.get("value", "on")
            elif tag in ("input", "button"):
                fields.setdefault(name, found.get("value", ""))
            elif tag == "select":
                self._select = name
                fields.setdefault(name, "")
            elif tag == "textarea":
                self._textarea = name
                fields.setdefault(name, "")
        if tag == "option" and self._form is not None and self._select:
            fields = self._form["fields"]
            if "selected" in found or not fields[self._select]:
                fields[self._select] = found.get("value", "")

    def handle_data(self, data: str) -> None:
        if self._form is not None and self._textarea:
            self._form["fields"][self._textarea] += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self._form = None
        elif tag == "select":
            self._select = ""
        elif tag == "textarea":
            self._textarea = ""


@pytest.fixture
def full_site(owner: User, monkeypatch: pytest.MonkeyPatch) -> dict[str, User]:
    """One of everything that a page can show."""

    def at_once(job: Any, *args: Any, **kwargs: Any) -> None:
        job(*args, **kwargs)

    monkeypatch.setattr("apps.accounts.emails.background_sender.submit", at_once)
    create_references()
    site = get_site_settings()
    site.registration_is_open = True
    site.save()
    teacher, contributor = create_account(Role.TEACHER), create_account(Role.CONTRIBUTOR)
    for user in (teacher, contributor, owner):
        user.community_since, user.public_name = timezone.now(), f"Membre {user.pk}"
        user.created_at = timezone.now() - timedelta(days=30)
        user.save()
    invite_user(email="invitee@example.test", role=Role.TEACHER, invited_by=owner)
    add_file(teacher, "image", make_image(), name="Image test")
    text = {"kind": Kind.TEXTE, "choices": (), "correct_choice": None, "answers": ("été",)}
    order = {**text, "kind": Kind.ORDRE, "answers": ("un", "deux", "trois")}
    drafts: list[dict[str, Any]] = [{}, text, order, picture_question(teacher)]
    for number, draft in enumerate(drafts):
        for private in (True, False):
            for status in (Status.PUBLISHED, Status.TO_CHECK):
                values: dict[str, Any] = {
                    "statement": f"Question test {number} {private} {status}"
                } | draft
                editor = teacher if private else owner
                make_question(editor, private=private, status=status, **values)
    report_error(Question.objects.earliest("pk"), "Commentaire test")
    finished, _ = make_game(teacher, {}, text), make_game(teacher, {"statement": "Autre"})
    classroom = Classroom.objects.create(teacher=teacher, name="Classe test", start_year=2026)
    finished.classroom = classroom
    finished.save()
    add_player(finished, "Alice")
    for action in (Action.START, Action.CLOSE, Action.END):
        command(finished, action)

    def write(statement: str) -> Writing:
        topic = Topic.objects.get(name="Articles")
        return Writing(level="A1", topic=topic, draft=make_draft(statement=statement))

    item = writing.publish(write("Question commune"), author=contributor)
    own = writing.publish(write("Question du professeur"), author=teacher)
    writing.propose(item.pk, write("Question corrigée"), reason="Raison test", by=teacher)
    writing.propose(own.pk, write("Autre correction"), reason="Raison test", by=contributor)
    comment = moderation.write_comment(item.pk, "Commentaire", by=teacher, objection="answer")
    hate = SeriousReport.Reason.HATE
    moderation.report_serious(item, reason=hate, text="Texte test", by=teacher)
    moderation.report_serious(comment, reason=hate, text="Texte test", by=contributor)
    return {"owner": owner, "teacher": teacher, "contributor": contributor}


def pages_of(client: Client) -> Iterator[Page]:
    """Follow the links. Two pages of the same kind are enough."""
    waiting, seen = deque(["/", "/espace/", "/confidentialite/"]), dict[str, int]()
    known = set(waiting)
    while waiting:
        address = waiting.popleft()
        response = client.get(address)
        assert response.status_code < 500, address
        if response.status_code >= 300:
            target = urljoin(address, response.headers.get("Location", address))
            links = {target}
        elif "text/html" not in response.headers["Content-Type"]:
            continue
        else:
            page = Page(address, response.text)
            links = page.links
            yield page
        for link in sorted(links - known):
            known.add(link)
            parts = urlsplit(link)
            if parts.netloc or parts.scheme or parts.path.startswith(("/media", "/static")):
                continue
            view = resolve(parts.path).view_name
            kind = f"{view} {'query' if parts.query else ''}"
            seen[kind] = seen.get(kind, 0) + 1
            if view not in SKIPPED and not view.startswith("admin") and seen[kind] <= 2:
                waiting.append(link)


def send(client: Client, form: dict[str, Any], values: dict[str, str]) -> str:
    """Send it, then forget its effect, so that the next one finds the same site."""
    mark = transaction.savepoint()
    # The form may sign the visitor out, or change other cookies.
    visitor = Client(raise_request_exception=False)
    for name, cookie in client.cookies.items():
        visitor.cookies[name] = cookie.value
    method = visitor.post if form["method"].lower() == "post" else visitor.get
    try:
        response = method(form["action"], values)
        error = getattr(response, "exc_info", None)
        return repr(error[1])[:90] if response.status_code >= 500 and error else ""
    finally:
        transaction.savepoint_rollback(mark)


@pytest.mark.parametrize("name", ["", "contributor", "teacher", "owner"])
def test_every_form_with_hostile_values(name: str, full_site: dict[str, User]) -> None:
    client = sign_in(full_site[name]) if name else Client()
    if not name:
        game = make_game(full_site["teacher"], {"statement": "Encore une"})
        assert client.get(f"/rejoindre/{game.pin}/").status_code == 200
    problems: dict[tuple[str, str], dict[str, str]] = {}
    tried = set()
    for page in list(pages_of(client)):
        for form in page.forms:
            # The same form is on many pages.
            known = (urlsplit(form["action"]).path, *sorted(form["fields"]))
            if known in tried:
                continue
            tried.add(known)
            action, fields = form["action"], form["fields"]
            view = resolve(urlsplit(action).path).view_name
            trials = [fields, *(dict.fromkeys(fields, value) for value in HOSTILE)]
            # One wrong value among good ones goes further than a form that is all wrong.
            trials += [fields | {key: value} for key in fields for value in ALONE]
            for values in trials:
                if error := send(client, form, values):
                    wrong = {k: v[:20] for k, v in values.items() if v != fields[k]}
                    problems.setdefault((view, error), wrong)
    assert problems == {}
    assert len(tried) >= {"": 5, "contributor": 10}.get(name, 30)
