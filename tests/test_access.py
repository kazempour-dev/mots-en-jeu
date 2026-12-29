"""Every page and every WebSocket, with every role."""

import uuid
from typing import Any

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import Client, RequestFactory
from django.urls import get_resolver, reverse

from apps.accounts.models import Role, User
from apps.core.middleware import AccessMiddleware
from apps.core.permissions import Access, is_allowed
from apps.core.ratelimit import RateLimit
from apps.games.routing import websocket_urlpatterns
from apps.practice import views as practice_views
from apps.questions.models import Question, Status
from apps.questions.views import bank
from apps.quizzes import services as quiz_services
from tests.conftest import create_account, sign_in
from tests.factories import make_question, make_quiz
from tests.test_production import PUBLIC_VIEWS, list_views

pytestmark = pytest.mark.django_db

# Everything that a role opens. A new page must be added here on purpose.
SIGNED_IN = {
    "accounts:change_email",
    "accounts:close_account",
    "accounts:confirm_email_change",
    "community:change",
    "community:choose_type",
    "community:comment",
    "community:create",
    "community:decide",
    "community:history",
    "community:item",
    "community:join",
    "community:list",
    "community:own",
    "community:practice",
    "community:report_comment",
    "community:report_item",
    "community:restore",
    "community:try",
    "accounts:dashboard",
    "accounts:logout",
    "accounts:password_change",
    "accounts:profile",
    "accounts:recovery_codes",
    "accounts:forget_device",
    "accounts:two_step_disable",
    "accounts:two_step_offer",
    "accounts:two_step_setup",
    # Everybody creates a quiz and hosts a game.
    "community:use_in_quiz",
    "core:help",
    "games:host",
    "games:launch",
    "games:list",
    "games:poster",
    "games:poster_qr_code",
    "games:qr_code",
    "games:sounds",
    "games:test",
    "games:try",
    "questions:change_status",
    "questions:choose_type",
    "questions:create",
    "questions:detail",
    "questions:dismiss",
    "questions:edit",
    "questions:list",
    "questions:reports",
    "quizzes:add_questions",
    "quizzes:change_item",
    "quizzes:copy",
    "quizzes:delete",
    "quizzes:detail",
    "quizzes:list",
    "quizzes:new",
    "quizzes:new_by_hand",
    "quizzes:rename",
    "quizzes:review_draft",
    "reports:game",
    "reports:review_game",
    "accounts:ask_to_teach",
    "core:first_game",
}
ADMIN = {
    "accounts:decide_teacher",
    "games:close_reports",
    "games:moderation",
    "games:stop",
    "accounts:erase_user",
    "community:close_objection",
    "community:decide_comment",
    "community:decide_item",
    "community:hide_account",
    "community:moderation",
    "accounts:cancel_invitation",
    "accounts:change_role",
    "accounts:deactivate_user",
    "accounts:reactivate_user",
    "accounts:resend_invitation",
    "accounts:reset_two_steps",
    "accounts:users",
    "core:site_settings",
    "core:site_settings_section",
    "core:test_email",
    "questions:reference_delete",
    "questions:reference_edit",
    "questions:references",
}
TEACHER = {
    "classrooms:delete",
    "classrooms:edit",
    "classrooms:list",
    "core:guide",
    "accounts:finish_tour",
    "games:certificate",
    "questions:import",
    "questions:import_confirm",
    "questions:import_detail",
    "questions:import_rejected",
    "questions:import_template",
    "questions:media",
    "questions:media_delete",
    "questions:report",
    "quizzes:share",
    "reports:change_classroom",
    "reports:classroom",
    "reports:classroom_csv",
    "reports:review_classroom",
    "reports:game_players",
    "reports:game_questions",
}
# Only the owner: members can host again, or not at all.
OWNER = {"games:switch_guest_games", "games:switch_member_games"}
EXPECTED = (
    dict.fromkeys(SIGNED_IN, Access.SIGNED_IN)
    | dict.fromkeys(TEACHER, Access.TEACHER)
    | dict.fromkeys(ADMIN, Access.ADMIN)
    | dict.fromkeys(OWNER, Access.OWNER)
)
ARGUMENTS: dict[str, Any] = {
    "slug": "themes",
    "level": "a1",
    "kind": "qcm",
    "question_type": "qcm",
    "game_id": uuid.UUID(int=1),
    "token": "test",
    "pin": "000000",
    "uidb64": "test",
}


def private_views() -> dict[str, Any]:
    views = dict(list_views(get_resolver().url_patterns))
    return {name: item for name, item in views.items() if name not in PUBLIC_VIEWS}


def address_of(name: str, item: Any) -> str:
    names = item.pattern.regex.groupindex or item.pattern.converters
    return reverse(name, kwargs={key: ARGUMENTS.get(key, 999_999) for key in names})


def test_every_page_declares_the_expected_role() -> None:
    declared = {name: getattr(v.callback, "access", None) for name, v in private_views().items()}
    assert declared == EXPECTED


@pytest.mark.parametrize("role", [None, *Role])
def test_every_page_with_every_role(role: Role | None) -> None:
    allowed = {
        None: set(),
        Role.CONTRIBUTOR: {Access.SIGNED_IN},
        Role.TEACHER: {Access.SIGNED_IN, Access.TEACHER},
        Role.ADMIN: {Access.SIGNED_IN, Access.TEACHER, Access.ADMIN},
        Role.OWNER: set(Access),
    }[role]
    user = create_account(role, two_steps=role in (Role.ADMIN, Role.OWNER)) if role else None
    for name, item in private_views().items():
        for method in ("get", "post"):
            client = sign_in(user) if user else Client()
            response = getattr(client, method)(address_of(name, item))
            if user is None:
                assert response.status_code == 302, name
                assert response.headers["Location"].startswith("/connexion/"), name
            else:
                assert (response.status_code == 403) == (EXPECTED[name] not in allowed), name


@pytest.mark.parametrize("role", list(Role))
def test_technical_admin_with_every_role(role: Role) -> None:
    client = sign_in(create_account(role, two_steps=role in (Role.ADMIN, Role.OWNER)))
    expected = 200 if role in (Role.ADMIN, Role.OWNER) else 403
    for url in ("/technique/", "/technique/accounts/user/", "/technique/jsi18n/"):
        assert client.get(url).status_code == expected


def test_a_page_without_declaration_is_closed_even_to_the_owner(owner: User) -> None:
    request = RequestFactory().get("/")
    request.user = owner
    request.session = {"two_steps_passed": True}  # type: ignore[assignment]
    request.resolver_match = None
    middleware = AccessMiddleware(lambda _: HttpResponse())

    def forgotten(request: object) -> HttpResponse:
        return HttpResponse()

    with pytest.raises(PermissionDenied):
        middleware.process_view(request, forgotten, (), {})
    request.user = AnonymousUser()
    with pytest.raises(PermissionDenied):
        middleware.process_view(request, forgotten, (), {})
    assert not is_allowed(owner, None)


def test_every_websocket_declares_a_role() -> None:
    declared = {
        str(p.pattern): p.callback.consumer_class.access  # type: ignore[attr-defined]
        for p in websocket_urlpatterns
    }
    assert declared == {
        "ws/jeu/<uuid:game_id>/": Access.PUBLIC,
        "ws/partie/<uuid:game_id>/": Access.PUBLIC,
        "ws/pilotage/<uuid:game_id>/": Access.SIGNED_IN,
    }


# The question bank


@pytest.fixture
def official(admin_user: User) -> Question:
    return make_question(
        admin_user,
        statement="Officielle visible",
        choices=("Mauvaise piste", "Solution secrète"),
        explanation="Explication secrète",
        status=Status.PUBLISHED,
    )


def test_teacher_cannot_list_or_change_official_questions(
    teacher_client: Client, official: Question
) -> None:
    assert "Officielle visible" not in teacher_client.get("/questions/").text
    assert teacher_client.get(f"/questions/{official.pk}/modifier/").status_code == 404
    for action in ("archive", "publish", "restore"):
        teacher_client.post("/questions/statut/", {"question": official.pk, action: ""})
    official.refresh_from_db()
    assert official.status == Status.PUBLISHED
    page = teacher_client.get(f"/questions/{official.pk}/").text
    assert "Signaler une erreur" in page
    assert "Modifier" not in page


def test_answers_stay_on_the_server_while_a_quiz_is_built(
    teacher_client: Client, teacher: User, official: Question
) -> None:
    quiz = make_quiz(teacher)
    url = f"/quiz/{quiz.pk}/ajouter/"
    page = teacher_client.get(url).text
    assert "Officielle visible" in page
    assert "secrète" not in page
    # The search must not work as a way to guess the answer either.
    assert "Officielle visible" not in teacher_client.get(url, {"text": "Solution secrète"}).text
    quiz_services.add_questions(quiz, [official.pk])
    assert "secrète" not in teacher_client.get(f"/quiz/{quiz.pk}/").text


def test_private_question_is_only_for_its_teacher(
    teacher: User, teacher_client: Client, admin_client: Client
) -> None:
    author = User.objects.create_user("c@example.test", "Collegue Test")
    question = make_question(
        author, private=True, statement="Question privée", status=Status.PUBLISHED
    )
    for client in (teacher_client, admin_client):
        assert client.get(f"/questions/{question.pk}/").status_code == 404
        assert client.get(f"/questions/{question.pk}/modifier/").status_code == 404
        client.post("/questions/statut/", {"question": question.pk, "archive": ""})
        assert client.post(f"/questions/{question.pk}/signaler/", {}).status_code == 404
    own = make_quiz(teacher)
    assert quiz_services.add_questions(own, [question.pk]) == 0
    question.refresh_from_db()
    assert question.status == Status.PUBLISHED

    # Shared inside a quiz: the colleague sees and plays it, but cannot take it away.
    quiz = make_quiz(author, question)
    quiz_services.share_quiz(quiz, [teacher.pk])
    assert teacher_client.get(f"/questions/{question.pk}/").status_code == 200
    assert teacher_client.get(f"/questions/{question.pk}/modifier/").status_code == 404
    assert teacher_client.post(f"/quiz/{quiz.pk}/lancer/", {"mode": "classique"}).status_code == 302
    copied = teacher_client.post(f"/quiz/{quiz.pk}/copier/", follow=True)
    assert "non copiées : 1" in copied.text


def test_practice_uses_only_official_questions(client: Client, teacher: User) -> None:
    make_question(teacher, private=True, status=Status.PUBLISHED)
    assert "pas encore de question" in client.post("/entrainement/", {"niveau": "A1"}).text


def test_unusual_volumes_are_stopped(
    client: Client, teacher_client: Client, official: Question, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bank, "ANSWERS_PER_TEACHER", RateLimit("test-a", 2, 60))
    codes = [teacher_client.get(f"/questions/{official.pk}/").status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    monkeypatch.setattr(practice_views, "ANSWERS_PER_ADDRESS", RateLimit("test-b", 1, 60))
    codes = []
    for _ in range(2):
        # A new visitor each time: only the address stays the same.
        visitor = Client()
        visitor.post("/entrainement/", {"niveau": "A1", "topic": "", "count": "5"})
        sent = {"number": "1", "answer": "1"}
        codes.append(visitor.post("/entrainement/question/", sent).status_code)
    assert codes == [302, 429]


# Every page


def test_every_form_needs_its_own_token(teacher: User, admin_user: User) -> None:
    client = Client(enforce_csrf_checks=True)
    for name, item in dict(list_views(get_resolver().url_patterns)).items():
        if name == "technique/login/":
            continue
        response = client.post(address_of(name, item))
        assert response.status_code == 403, name


@pytest.mark.parametrize(
    "url", ["/", "/connexion/", "/entrainement/", "/rejoindre/", "/n-existe-pas/", "/questions/"]
)
def test_every_answer_is_protected(client: Client, url: str) -> None:
    headers = client.get(url).headers
    policy = headers["Content-Security-Policy"]
    assert "default-src 'self'" in policy
    assert "unsafe" not in policy
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Referrer-Policy"] == "same-origin"


def test_texts_of_people_are_never_code(teacher_client: Client, teacher: User) -> None:
    code = "<img src=x onerror=alert(1)>"
    question = make_question(
        teacher,
        private=True,
        statement=code,
        choices=(code, "Choix B"),
        explanation=code,
        status=Status.PUBLISHED,
    )
    quiz = make_quiz(teacher, question)
    quiz_services.rename_quiz(quiz, code)
    User.objects.filter(pk=teacher.pk).update(name=code)
    for url in (
        "/espace/",
        "/questions/",
        f"/questions/{question.pk}/",
        f"/questions/{question.pk}/modifier/",
        "/quiz/",
        f"/quiz/{quiz.pk}/",
        f"/quiz/{quiz.pk}/lancer/",
    ):
        page = teacher_client.get(url).text
        assert "&lt;img" in page, url
        assert "<img src=x" not in page, url


def test_login_and_forms_never_lead_to_another_site(teacher_client: Client, teacher: User) -> None:
    for target in ("https://pirate.test/", "//pirate.test/", "javascript:alert(1)"):
        response = teacher_client.post("/questions/statut/", {"next": target})
        assert response.headers["Location"] == "/questions/"
