"""A game without an account: what a visitor may do, and everything that stays closed."""

import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from asgiref.sync import sync_to_async
from django.conf import settings
from django.contrib.sessions.models import Session
from django.db import IntegrityError, transaction
from django.test import Client, RequestFactory
from django.utils import timezone

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.core.models import SiteSettings
from apps.core.ratelimit import RateLimit, client_network
from apps.core.selectors import get_site_settings
from apps.games.consumers import GUEST_GAME, Close
from apps.games.domain.modes import Mode
from apps.games.domain.states import State
from apps.games.models import Game, GameQuestion, GameReport, Player
from apps.games.selectors import games_of, public_state
from apps.games.services import hosting, limits, playing, privacy, safety
from apps.games.views import guest
from apps.questions.models import Question, Status
from apps.quizzes.services import save_draft
from tests.factories import add_player, create_references, make_question, make_quiz
from tests.test_game_live import connect

pytestmark = pytest.mark.django_db
CREATE = "/partie/"
CHOICE = {"levels": ["A1"], "count": "5", "mode": "classique", "team_count": "2"}


@pytest.fixture
def official(admin_user: User) -> list[Question]:
    create_references()
    return [
        make_question(
            admin_user,
            status=Status.PUBLISHED,
            statement=f"Question test {n}",
            choices=("Fausse piste", f"Solution secrète {n}"),
            explanation="Explication secrète",
        )
        for n in range(6)
    ]


def create(client: Client, **changes: Any) -> Game:
    response = client.post(CREATE, CHOICE | changes)
    assert response.status_code == 302, response.text
    return Game.objects.get(public_id=client.session[GUEST_GAME])


def make(official: list[Question], **changes: Any) -> Game:
    options: dict[str, Any] = {"title": "Partie test", "mode": Mode.CLASSIQUE} | changes
    return hosting.create_guest_game([question.pk for question in official], **options)


# Creating


def test_a_visitor_creates_a_game(client: Client, official: list[Question]) -> None:
    assert "Créer une partie" in client.get("/").text
    page = client.get(CREATE).text
    assert "secrète" not in page
    assert "Question test" not in page
    assert "Évaluation" not in page
    game = create(client, is_automatic="on", auto_seconds="6")
    assert (game.teacher, game.quiz, game.classroom) == (None, None, None)
    assert game.is_by_member
    assert not game.is_test
    assert (game.auto_seconds, game.questions.count()) == (6, 5)
    screen = client.get(f"/partie/{game.public_id}/")
    assert screen.status_code == 200
    assert "no-store" in screen.headers["Cache-Control"]
    assert f"/ws/partie/{game.public_id}/" in screen.text
    assert "secrète" not in screen.text
    for closed in ("/parties/", "/rapports/", "certificat", "Voir les résultats"):
        assert closed not in screen.text
    assert client.get(f"/partie/{game.public_id}/qr.svg").status_code == 200
    assert "Reprendre la partie" in client.get(CREATE).text


def test_only_official_questions_and_simple_options(
    client: Client, teacher: User, official: list[Question]
) -> None:
    private = make_question(
        teacher, private=True, status=Status.PUBLISHED, statement="Question privée"
    )
    draft = make_question(teacher, statement="Question brouillon")
    game = create(client, count="20", title="Titre pirate", quiz="1", classroom="1")
    statements = set(game.questions.values_list("statement", flat=True))
    assert statements == {question.statement for question in official}
    assert game.title != "Titre pirate"
    with pytest.raises(BusinessError):
        make([private, draft])
    with pytest.raises(BusinessError):
        make(official, mode=Mode.EVALUATION)
    wrong_choices: list[dict[str, Any]] = [
        {"mode": "evaluation"},
        {"mode": "equipes", "team_count": "500"},
        {"count": "21"},
        {"count": "-1"},
        {"levels": ["Z9"]},
        {"topics": ["999999"]},
        {"levels": []},
        {"is_automatic": "on", "auto_seconds": "0"},
    ]
    for wrong in wrong_choices:
        response = client.post(CREATE, CHOICE | wrong)
        assert response.status_code == 200, wrong
        assert "errorlist" in response.text, wrong
    assert Game.objects.count() == 1


def test_one_game_for_each_browser(client: Client, official: list[Question]) -> None:
    first = create(client)
    second = create(client)
    first.refresh_from_db()
    assert first.state == State.FINISHED
    assert second.state == State.LOBBY
    assert client.get(f"/partie/{first.public_id}/").status_code == 302


def test_an_account_uses_its_own_page(
    contributor_client: Client, teacher_client: Client, official: list[Question]
) -> None:
    for account in (contributor_client, teacher_client):
        response = account.post(CREATE, CHOICE)
        assert response.headers["Location"] == "/quiz/nouveau/"
        assert "Pas de code" not in account.get("/").text
    assert not Game.objects.exists()


# Strangers


def test_another_browser_cannot_host(
    client: Client, teacher_client: Client, admin_client: Client, official: list[Question]
) -> None:
    game = create(client)
    stranger = Client()
    create(stranger)
    for other in (Client(), stranger, teacher_client, admin_client):
        page = other.get(f"/partie/{game.public_id}/")
        assert page.status_code == 302
        assert other.get(f"/partie/{game.public_id}/qr.svg").status_code == 404
    for other in (client, teacher_client, admin_client):
        for address in (f"/parties/{game.public_id}/", f"/rapports/partie/{game.public_id}/"):
            assert other.get(address).status_code in (302, 404), address


def test_creating_a_game_opens_no_other_page(client: Client, official: list[Question]) -> None:
    create(client)
    for address in ("/quiz/", "/quiz/nouveau/", "/questions/", "/parties/", "/communaute/"):
        response = client.get(address)
        assert response.status_code == 302, address
        assert response.headers["Location"].startswith("/connexion/"), address


def test_the_number_of_a_teacher_game_opens_nothing(
    client: Client, teacher: User, official: list[Question]
) -> None:
    """Even if the session held the number of a game with a teacher."""
    game = hosting.create_game(make_quiz(teacher, *official), teacher=teacher, mode=Mode.CLASSIQUE)
    create(client)
    session = client.session
    session[GUEST_GAME] = str(game.public_id)
    session.save()
    assert client.get(f"/partie/{game.public_id}/").status_code == 302
    assert client.get(f"/partie/{game.public_id}/qr.svg").status_code == 404


# Limits


def test_limits_of_one_browser_and_one_address(
    official: list[Question], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(guest, "GAMES_PER_ADDRESS", RateLimit("test-address", 2, 60))
    # A new visitor each time: only the address stays the same.
    codes = [Client().post(CREATE, CHOICE).status_code for _ in range(3)]
    assert codes == [302, 302, 429]
    monkeypatch.setattr(guest, "GAMES_PER_ADDRESS", RateLimit("test-wide", 50, 60))
    monkeypatch.setattr(guest, "GAMES_PER_BROWSER", RateLimit("test-browser", 2, 60))
    client = Client()
    codes = [client.post(CREATE, CHOICE).status_code for _ in range(3)]
    # The very first game already counts: the session is created before the browser is counted,
    # so a browser that keeps its cookie cannot create one more game than the limit allows.
    assert codes == [302, 302, 429]


def test_limits_of_all_visitors(
    client: Client, official: list[Question], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(limits, "GUEST_RUNNING_GAMES", 1)
    game = create(client)
    refused = Client().post(CREATE, CHOICE)
    assert "très utilisé" in refused.text
    assert Game.objects.count() == 1
    monkeypatch.setattr(limits, "GUEST_PLAYERS", 2)
    add_player(game, "Alice")
    add_player(game, "Bob")
    with pytest.raises(BusinessError, match="complète"):
        add_player(game, "Chloe")
    monkeypatch.setattr(limits, "GUEST_PLAYERS", 30)
    monkeypatch.setattr(limits, "ALL_GUEST_PLAYERS", 2)
    with pytest.raises(BusinessError, match="très utilisé"):
        add_player(game, "Chloe")


def test_a_class_keeps_its_places(
    teacher: User, official: list[Question], monkeypatch: pytest.MonkeyPatch
) -> None:
    game = make(official)
    monkeypatch.setattr(limits, "is_busy", lambda: True)
    with pytest.raises(BusinessError):
        make(official)
    with pytest.raises(BusinessError):
        add_player(game, "Alice")
    lesson = hosting.create_game(
        make_quiz(teacher, *official), teacher=teacher, mode=Mode.CLASSIQUE
    )
    add_player(lesson, "Alice")


def test_a_home_network_counts_once() -> None:
    def network(address: str) -> str:
        return client_network(RequestFactory().get("/", REMOTE_ADDR=address))

    assert network("2001:db8:1:2::1") == network("2001:db8:1:2:ffff::9")
    assert network("2001:db8:1:2::1") != network("2001:db8:1:3::1")
    assert network("192.0.2.1") != network("192.0.2.2")


def test_an_abandoned_game_ends_early(teacher: User, official: list[Question]) -> None:
    game = make(official)
    lesson = hosting.create_game(
        make_quiz(teacher, *official), teacher=teacher, mode=Mode.CLASSIQUE
    )
    Game.objects.update(last_activity_at=timezone.now() - timedelta(minutes=16))
    assert hosting.end_idle_games(now=timezone.now()) == 1
    game.refresh_from_db()
    lesson.refresh_from_db()
    assert (game.state, lesson.state) == (State.FINISHED, State.LOBBY)


# The owner and the administrators


def test_the_owner_stops_the_games_of_visitors(
    client: Client, owner_client: Client, admin_client: Client, official: list[Question]
) -> None:
    game = create(client)
    address = "/administration/parties/sans-compte/"
    assert admin_client.post(address).status_code == 403
    assert client.post(address).status_code == 302
    assert get_site_settings().guest_games_are_open
    owner_client.post(address)
    game.refresh_from_db()
    assert game.state == State.FINISHED
    assert "arrêtées" in client.get(CREATE).text
    client.post(CREATE, CHOICE)
    assert Game.objects.count() == 1
    assert "Pas de code" not in client.get("/").text
    with pytest.raises(BusinessError):
        make(official)
    owner_client.post(address, {"open": "1"})
    create(client)


def test_the_two_switches_are_separate(
    owner: User, contributor: User, official: list[Question]
) -> None:
    game = make(official)
    own = hosting.create_game(
        save_draft(title="Quiz test", owner=contributor, question_ids=[official[0].pk]),
        teacher=contributor,
        mode=Mode.CLASSIQUE,
    )
    assert safety.set_guest_games(are_open=False, by=owner) == 1
    own.refresh_from_db()
    assert own.state == State.LOBBY
    safety.set_guest_games(are_open=True, by=owner)
    game = make(official)
    assert safety.set_member_games(are_open=False, by=owner) == 1
    game.refresh_from_db()
    assert game.state == State.LOBBY


def test_an_administrator_stops_a_reported_game(
    admin_user: User, admin_client: Client, official: list[Question]
) -> None:
    game = make(official)
    player, _ = add_player(game, "Alice")
    safety.report_game(player, reason=GameReport.Reason.values[0], comment="")
    page = admin_client.get("/administration/parties/").text
    assert "Sans compte" in page
    assert "Bloquer le compte" not in page
    assert not games_of(admin_user).exists()
    admin_client.post(f"/administration/parties/{game.public_id}/arreter/")
    game.refresh_from_db()
    assert game.state == State.FINISHED


# Data


def test_the_whole_game_is_erased(teacher: User, official: list[Question]) -> None:
    now = timezone.now()
    old, reported, recent, running = (make(official) for _ in range(4))
    lesson = hosting.create_game(
        make_quiz(teacher, *official), teacher=teacher, mode=Mode.CLASSIQUE
    )
    for game in (old, reported, recent, lesson):
        add_player(game, "Alice")
    player = Player.objects.get(game=reported)
    safety.report_game(player, reason=GameReport.Reason.values[0], comment="")
    for game in (old, reported, recent, lesson):
        hosting.end_game(game.pk)
    Game.objects.filter(pk__in=[old.pk, reported.pk, lesson.pk]).update(
        finished_at=now - timedelta(hours=24)
    )
    assert privacy.erase_guest_games(now=now) == 1
    assert set(Game.objects.all()) == {reported, recent, running, lesson}
    assert not Player.objects.filter(game=old.pk).exists()
    assert not GameQuestion.objects.filter(game=old.pk).exists()
    safety.close_reports(reported.pk)
    assert privacy.erase_guest_games(now=now) == 1
    # The questions themselves stay.
    assert Question.objects.count() == len(official)


def test_the_database_refuses_other_games_without_a_teacher(
    teacher: User, official: list[Question]
) -> None:
    game = make(official)
    quiz = make_quiz(teacher, *official)
    for change in (
        {"is_by_member": False},
        {"is_test": True},
        {"quiz": quiz},
        {"mode": Mode.EVALUATION.value},
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            Game.objects.filter(pk=game.pk).update(**change)


def test_the_form_needs_its_token(official: list[Question]) -> None:
    assert Client(enforce_csrf_checks=True).post(CREATE, CHOICE).status_code == 403
    assert Client().get(f"/partie/{uuid.uuid4()}/").status_code == 302
    assert not Game.objects.exists()
    assert not Session.objects.exists()


# The connection of the big screen


@pytest.fixture
def _site(transactional_db: None) -> Iterator[None]:
    SiteSettings.objects.get_or_create()
    yield


def as_guest(game: Game, session: str) -> Any:
    return connect(f"/ws/partie/{game.public_id}/", f"{settings.SESSION_COOKIE_NAME}={session}")


def visitor() -> tuple[Game, str]:
    client = Client()
    game = create(client)
    return game, client.cookies[settings.SESSION_COOKIE_NAME].value


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_only_the_creator_controls_the_game(
    _site: None, official: list[Question], teacher: User
) -> None:
    game, session = await sync_to_async(visitor)()
    _, other_session = await sync_to_async(visitor)()
    for wrong in ("", "faux", other_session):
        async with as_guest(game, wrong) as stranger:
            assert await stranger.closing_code() == Close.NOT_FOUND
    # The connection of teachers stays closed to the creator.
    path, cookie = f"/ws/pilotage/{game.public_id}/", f"{settings.SESSION_COOKIE_NAME}={session}"
    async with connect(path, cookie) as browser:
        assert await browser.closing_code() == Close.NOT_AUTHENTICATED

    player, _ = await sync_to_async(add_player)(game, "Alice")
    async with as_guest(game, session) as host:
        state = await host.next("state")
        await host.send("game.start", state_version=state["version"])
        await host.next("state", state="QUESTION_OPEN")
        assert "secrète" not in str([m for m in host.received if "explanation" in str(m)])
        public = await sync_to_async(public_state)(game.pk)
        assert "correct" not in str(public)
        await sync_to_async(playing.submit_answer)(
            player, position=1, value=2, received_at=timezone.now()
        )
        version = (await sync_to_async(public_state)(game.pk))["version"]
        await host.send("question.close", state_version=version)
        await host.next("state", state="QUESTION_CLOSED")
        # Once the game is gone, the open screen controls nothing any more.
        await sync_to_async(Game.objects.filter(pk=game.pk).delete)()
        await host.send("game.end", state_version=1)
        assert await host.closing_code() == Close.NOT_FOUND
