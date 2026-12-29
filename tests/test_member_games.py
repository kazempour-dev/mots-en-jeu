"""Everybody hosts: what a member may do, what stays secret, and how a game is stopped."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from django.core import mail
from django.db import IntegrityError, transaction
from django.test import Client
from django.utils import timezone
from pytest_django import Settings

from apps.accounts import emails, teachers
from apps.accounts.models import Role, TeacherRequest, User
from apps.classrooms.models import Classroom
from apps.core.errors import BusinessError
from apps.core.models import BlockedWord, SiteSettings
from apps.core.ratelimit import RateLimit
from apps.core.school_domains import domain_of, is_listed
from apps.core.selectors import get_site_settings
from apps.games.consumers import PLAYER_COOKIE
from apps.games.domain.modes import Mode
from apps.games.domain.states import Action, State
from apps.games.models import Game, GameReport, Player
from apps.games.selectors import host_info, public_state
from apps.games.services import hosting, playing, privacy
from apps.questions.models import Question, Status
from apps.questions.views import bank
from apps.quizzes.models import Quiz
from apps.quizzes.selectors import addable_questions
from apps.quizzes.services import add_questions, save_draft
from tests.conftest import sign_in
from tests.factories import add_player, make_question, make_quiz

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _mail_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    def submit(action: Callable[..., object], *args: Any, **kwargs: Any) -> None:
        action(*args, **kwargs)

    monkeypatch.setattr(emails.background_sender, "submit", submit)


SECRETS = ("Enonce officiel", "Solution officielle", "Explication officielle", "Fausse piste")


@pytest.fixture
def member(contributor: User) -> User:
    return contributor


@pytest.fixture
def member_client(contributor_client: Client) -> Client:
    return contributor_client


@pytest.fixture
def official(admin_user: User) -> Question:
    return make_question(
        admin_user,
        statement="Enonce officiel",
        choices=("Fausse piste", "Solution officielle"),
        explanation="Explication officielle",
        status=Status.PUBLISHED,
    )


@pytest.fixture
def quiz(member: User, official: Question) -> Quiz:
    return save_draft(title="Quiz du membre", owner=member, question_ids=[official.pk])


def host(quiz: Quiz, member: User, **changes: Any) -> Game:
    options: dict[str, Any] = {"teacher": member, "mode": Mode.CLASSIQUE} | changes
    return hosting.create_game(quiz, **options)


def command(game: Game, *actions: Action) -> None:
    for action in actions:
        game.refresh_from_db()
        hosting.run_command(game.pk, action, seen_version=game.state_version)
    game.refresh_from_db()


def set_limits(**values: Any) -> None:
    SiteSettings.objects.filter(pk=get_site_settings().pk).update(**values)


# Answers stay secret


def test_a_member_never_reads_an_official_question(
    member_client: Client, quiz: Quiz, official: Question
) -> None:
    new = member_client.post(
        "/quiz/nouveau/",
        {"levels": ["A1"], "topics": [official.topic_id], "count": "10"},
        follow=True,
    )
    assert new.redirect_chain[-1][0].startswith("/quiz/nouveau/"), new.redirect_chain
    pages = [new.text]
    for url in (
        "/quiz/",
        f"/quiz/{quiz.pk}/",
        f"/quiz/{quiz.pk}/ajouter/",
        f"/quiz/{quiz.pk}/ajouter/?text=officiel",
        f"/quiz/{quiz.pk}/lancer/",
        "/questions/",
        "/questions/?text=officiel",
        "/communaute/?text=officiel",
        "/questions/signalements/",
    ):
        response = member_client.get(url)
        assert response.status_code == 200, url
        pages.append(response.text)
    assert "Articles" in pages[2], "The level, the topic and the type are shown."
    assert not [word for page in pages for word in SECRETS if word in page]


def test_a_member_cannot_pick_or_open_an_official_question(
    member_client: Client, member: User, official: Question
) -> None:
    own = make_quiz(member)
    member_client.post(f"/quiz/{own.pk}/ajouter/", {"question": official.pk})
    assert add_questions(own, [official.pk]) == 0
    assert not addable_questions(own).exists()
    for url in ("", "modifier/"):
        assert member_client.get(f"/questions/{official.pk}/{url}").status_code == 404
    assert member_client.post(f"/questions/{official.pk}/signaler/", {}).status_code == 403
    member_client.post("/questions/statut/", {"question": official.pk, "archive": ""})
    official.refresh_from_db()
    assert official.status == Status.PUBLISHED


def test_a_copied_quiz_brings_no_question_of_somebody_else(
    member_client: Client, teacher: User, member: User, official: Question
) -> None:
    other = make_quiz(teacher, official)
    other.shared_with.add(member)
    for url in ("", "copier/", "lancer/"):
        assert member_client.post(f"/quiz/{other.pk}/{url}").status_code in (404, 405), url
        assert member_client.get(f"/quiz/{other.pk}/{url}").status_code in (404, 405), url


def test_the_host_sees_the_answer_only_after_closing(quiz: Quiz, member: User) -> None:
    game = host(quiz, member)
    add_player(game, "Alice")
    command(game, Action.START)
    game.questions.update(opened_at=timezone.now() - timedelta(seconds=5))
    seen = str((public_state(game.pk), host_info(game.pk)))
    assert "Explication officielle" not in seen
    assert "correct" not in seen
    assert "solution" not in {key for key, value in public_state(game.pk).items() if value}
    command(game, Action.CLOSE)
    assert "Explication officielle" in str(public_state(game.pk))


def test_a_member_gets_general_results_and_no_export(
    member_client: Client, member: User, quiz: Quiz
) -> None:
    game = host(quiz, member)
    alice, _ = add_player(game, "Alice Secret")
    command(game, Action.START)
    playing.submit_answer(alice, position=1, value=1, received_at=timezone.now())
    command(game, Action.CLOSE, Action.END)
    page = member_client.get(f"/parties/{game.public_id}/rapport/")
    assert page.status_code == 200
    assert "Thèmes à revoir" in page.text
    assert not [word for word in (*SECRETS, "Alice Secret") if word in page.text]
    assert ".csv" not in page.text
    for url in ("joueurs.csv", "questions.csv"):
        assert member_client.get(f"/parties/{game.public_id}/{url}").status_code in (403, 404)
    # The members of the site do not see the games of each other.
    other = sign_in(User.objects.create_user("x@example.test", "X", role=Role.CONTRIBUTOR))
    assert other.get(f"/parties/{game.public_id}/rapport/").status_code == 404
    review = member_client.post(f"/parties/{game.public_id}/revision/", follow=True)
    assert not [word for word in SECRETS if word in review.text]


# Limits


def test_one_game_at_a_time_and_a_number_for_each_day(quiz: Quiz, member: User) -> None:
    set_limits(member_games_per_day=2)
    first = host(quiz, member)
    # A trial is not a game for other people.
    host(quiz, member, is_test=True)
    with pytest.raises(BusinessError, match="Terminez d'abord"):
        host(quiz, member)
    command(first, Action.END)
    command(host(quiz, member), Action.END)
    with pytest.raises(BusinessError, match="2 parties aujourd'hui"):
        host(quiz, member)
    Game.objects.update(created_at=timezone.now() - timedelta(days=1))
    host(quiz, member)


def test_the_number_of_players(quiz: Quiz, member: User) -> None:
    set_limits(member_players=2)
    game = host(quiz, member)
    add_player(game, "Alice")
    add_player(game, "Chloé")
    with pytest.raises(BusinessError, match="complète"):
        playing.join_game(game, "Bob")


def test_no_assessment_and_no_class(quiz: Quiz, member: User, member_client: Client) -> None:
    classroom = Classroom.objects.create(name="Classe test", start_year=2026, teacher=member)
    for changes in ({"mode": Mode.EVALUATION}, {"classroom": classroom}):
        with pytest.raises(BusinessError, match="accès enseignant"):
            host(quiz, member, **changes)
    member_client.post(f"/quiz/{quiz.pk}/lancer/", {"mode": Mode.EVALUATION})
    assert not Game.objects.exists()
    game = host(quiz, member)
    with pytest.raises(IntegrityError), transaction.atomic():
        Game.objects.filter(pk=game.pk).update(mode=Mode.EVALUATION)


def test_classes_come_first_when_the_site_is_busy(
    quiz: Quiz, member: User, teacher: User, official: Question, settings: Settings
) -> None:
    settings.GAME_BUSY_PLAYERS = 1
    game = host(quiz, member)
    lesson = host(make_quiz(teacher, official), teacher)
    add_player(lesson, "Alice")
    with pytest.raises(BusinessError, match="très utilisé"):
        playing.join_game(game, "Bob")
    command(game, Action.END)
    with pytest.raises(BusinessError, match="très utilisé"):
        host(quiz, member)
    playing.join_game(lesson, "Chloé")
    host(make_quiz(teacher, official), teacher)


def test_questions_and_pictures_of_members_are_limited(
    member_client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bank, "QUESTIONS_PER_MEMBER", RateLimit("test-m", 1, 60))
    codes = [member_client.post("/questions/nouvelle/qcm/", {}).status_code for _ in range(2)]
    assert codes == [200, 429]
    assert 'type="file"' not in member_client.get("/questions/nouvelle/qcm/").text


def test_the_title_on_the_big_screen_is_polite(member_client: Client, quiz: Quiz) -> None:
    BlockedWord.objects.create(word="vilain")
    url = f"/quiz/{quiz.pk}/titre/"
    page = member_client.post(url, {"title": "Mon vilain quiz"}, follow=True)
    assert "pas accepté" in page.text
    quiz.refresh_from_db()
    assert "vilain" not in quiz.title.lower()
    with pytest.raises(BusinessError, match="pas accepté"):
        save_draft(
            title="Vilain",
            owner=quiz.owner,
            question_ids=[item.question_id for item in quiz.items.all()],
        )


# Safety


def test_a_player_reports_a_game(
    quiz: Quiz, member: User, admin_client: Client, admin_user: User, client: Client
) -> None:
    game = host(quiz, member)
    _, token = add_player(game, "Alice")
    url = f"/jeu/{game.public_id}/signaler-partie/"
    assert client.get(url).status_code == 302
    client.cookies[PLAYER_COOKIE] = token
    assert client.get(url).status_code == 200
    assert "Choisis une raison" in client.post(url, {}).text
    reason = GameReport.Reason.values[0]
    assert "Merci" in client.post(url, {"reason": reason, "comment": "Titre méchant"}).text
    assert "déjà signalé" in client.post(url, {"reason": reason}).text
    assert GameReport.objects.count() == 1
    (message,) = mail.outbox
    assert message.to == [admin_user.email]
    assert "Alice" not in str(message.body)

    page = admin_client.get("/administration/parties/").text
    assert "Titre méchant" in page
    assert "Alice" not in page
    admin_client.post(f"/administration/parties/{game.public_id}/arreter/")
    game.refresh_from_db()
    assert game.state == State.FINISHED
    admin_client.post(f"/administration/parties/{game.public_id}/classer/")
    assert "Titre méchant" not in admin_client.get("/administration/parties/").text
    privacy.forget_closed_reports(now=timezone.now() + timedelta(days=31))
    assert not GameReport.objects.exists()


def test_a_player_of_another_game_cannot_report(
    quiz: Quiz, member: User, teacher: User, official: Question, client: Client
) -> None:
    game = host(quiz, member)
    _, token = add_player(host(make_quiz(teacher, official), teacher), "Alice")
    client.cookies[PLAYER_COOKIE] = token
    client.post(f"/jeu/{game.public_id}/signaler-partie/", {"reason": "other"})
    assert not GameReport.objects.exists()


def test_the_switch_stops_only_the_games_of_members(
    quiz: Quiz,
    member: User,
    teacher: User,
    official: Question,
    owner_client: Client,
    admin_client: Client,
) -> None:
    game, lesson = host(quiz, member), host(make_quiz(teacher, official), teacher)
    url = "/administration/parties/membres/"
    assert admin_client.post(url).status_code == 403
    owner_client.post(url)
    game.refresh_from_db()
    lesson.refresh_from_db()
    assert (game.state, lesson.state) == (State.FINISHED, State.LOBBY)
    with pytest.raises(BusinessError, match="arrêtées"):
        host(quiz, member)
    host(make_quiz(teacher, official), teacher)
    owner_client.post(url, {"open": "1"})
    host(quiz, member)


def test_blocking_an_account_stops_its_games(
    quiz: Quiz, member: User, admin_client: Client
) -> None:
    game = host(quiz, member)
    admin_client.post(f"/administration/utilisateurs/{member.pk}/desactiver/")
    game.refresh_from_db()
    assert game.state == State.FINISHED


def test_names_disappear_within_a_day(quiz: Quiz, member: User) -> None:
    game = host(quiz, member)
    add_player(game, "Alice")
    command(game, Action.END)
    assert game.finished_at
    assert privacy.anonymise_old_games(now=game.finished_at + timedelta(hours=22)) == 0
    # The clock looks every hour.
    assert privacy.anonymise_old_games(now=game.finished_at + timedelta(hours=23, minutes=1)) == 1
    assert Player.objects.get().nickname == "Joueur 1"


def test_a_closed_account_takes_its_games_away(
    quiz: Quiz, member: User, official: Question
) -> None:
    make_question(member, private=True)
    host(quiz, member)
    client = sign_in(member)
    client.post("/espace/profil/supprimer/", {"password": "Mot-de-passe-test-1"})
    assert not Quiz.objects.exists()
    assert not Game.objects.exists()
    assert list(Question.objects.all()) == [official]
    member.refresh_from_db()
    assert member.erased_at


# Teachers


@pytest.mark.parametrize(
    "email",
    [
        "prof@ecole.example.evil.com",
        "prof@eleves.ecole.example",
        "prof@ecole.example.",
        "prof@notecole.example",
        '"prof@ecole.example"@evil.com',
        "prof@ecole-example",
        "ecole.example",
        "prof@\u0435cole.example",
    ],
)
def test_false_domains(email: str) -> None:
    assert not is_listed(email, ["ecole.example", ""])


def test_the_exact_domain() -> None:
    assert is_listed("Prof@ECOLE.example", [" ecole.example "])
    assert domain_of("a@b@c.ch") == "c.ch"
    assert not is_listed("sans-arobase", [""])


def test_a_listed_school_is_accepted_at_once(member: User) -> None:
    set_limits(teacher_domains="ecole.example\nexample.test")
    client = sign_in(member)
    client.post("/espace/enseignant/", {"school": "École Test, Genève"})
    member.refresh_from_db()
    assert member.role == Role.TEACHER
    assert not mail.outbox


@pytest.mark.parametrize(("button", "role"), [("accept", Role.TEACHER), ("refuse", "contributor")])
def test_a_person_decides_for_the_others(
    member: User,
    owner_client: Client,
    owner: User,
    button: str,
    role: str,
    django_capture_on_commit_callbacks: Callable[..., Any],
) -> None:
    client = sign_in(member)
    client.post("/espace/enseignant/", {"school": "École Test, Genève"})
    member.refresh_from_db()
    assert member.role == Role.CONTRIBUTOR
    assert owner.email in mail.outbox[0].to
    assert "École Test, Genève" in str(mail.outbox[0].body)
    assert "Votre demande est envoyée" in client.get("/espace/").text
    # A second request changes nothing.
    client.post("/espace/enseignant/", {"school": "Autre"})
    request = TeacherRequest.objects.get()
    assert "École Test, Genève" in owner_client.get("/administration/utilisateurs/").text
    url = f"/administration/demandes/{request.pk}/"
    assert client.post(url, {"accept": ""}).status_code == 403
    with django_capture_on_commit_callbacks(execute=True):
        owner_client.post(url, {button: ""})
    member.refresh_from_db()
    assert member.role == role
    assert mail.outbox[-1].to == [member.email]
    # The other button comes too late.
    owner_client.post(url, {"accept": ""})
    member.refresh_from_db()
    assert member.role == role


def test_a_request_never_makes_an_administrator(member: User, owner: User) -> None:
    teachers.ask_to_teach(member.pk, "École Test")
    request = TeacherRequest.objects.get()
    with pytest.raises(BusinessError):
        teachers.decide(request.pk, accept=True, by=member)
    teachers.decide(request.pk, accept=True, by=owner)
    member.refresh_from_db()
    assert member.role == Role.TEACHER
    with pytest.raises(BusinessError):
        teachers.ask_to_teach(owner.pk, "École Test")


def test_a_new_address_needs_a_new_check(teacher: User) -> None:
    set_limits(teacher_domains="ecole.example")
    teachers.check_new_address(teacher)
    assert teacher.role == Role.CONTRIBUTOR
    assert teachers.pending_request(teacher)
    teacher.email = "prof@ecole.example"
    TeacherRequest.objects.all().delete()
    teacher.role = Role.TEACHER
    teachers.check_new_address(teacher)
    assert teacher.role == Role.TEACHER


def test_no_public_mailbox_on_the_list(owner_client: Client, admin_client: Client) -> None:
    url = "/administration/reglages/parties/"
    data = {"member_running_games": 1, "member_games_per_day": 5, "member_players": 40}
    assert "Tout le monde" in owner_client.post(url, data | {"teacher_domains": "gmail.com"}).text
    assert "pas un domaine" in owner_client.post(url, data | {"teacher_domains": "a b@c"}).text
    owner_client.post(url, data | {"teacher_domains": "@Ecole.example\necole.example"})
    assert get_site_settings().teacher_domains == "ecole.example"
    admin_client.post(url, data | {"teacher_domains": "pirate.example"})
    assert get_site_settings().teacher_domains == "ecole.example"
