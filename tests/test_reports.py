"""Classes, reports, export and anonymisation."""

import csv
import io
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.classrooms.models import Classroom, current_school_year
from apps.core.errors import BusinessError
from apps.core.models import SiteSettings
from apps.games.domain.states import Action
from apps.games.models import Answer, Game, Player
from apps.games.services import hosting, playing
from apps.games.services.privacy import anonymise_old_games
from apps.questions.domain.drafts import Kind
from apps.reports.domain.rates import Rate, hardest, neutralise, to_percent
from apps.reports.selectors import build_report, player_results
from tests.conftest import PASSWORD
from tests.factories import add_player, make_game

TEXT = {"kind": Kind.TEXTE, "choices": (), "correct_choice": None, "answers": ("été",)}


@pytest.fixture
def classroom(teacher: User) -> Classroom:
    return Classroom.objects.create(name="Classe test", start_year=2026, teacher=teacher)


@pytest.fixture
def other_client(db: None) -> Client:
    client = Client()
    client.force_login(User.objects.create_user("autre@example.test", "Autre Prof", PASSWORD))
    return client


def play(game: Game, *rounds: dict[Player, int | str]) -> Game:
    """Play the given answers, one round per question, then end the game."""
    for position, answers in enumerate(rounds, start=1):
        if position > 1:
            _command(game, Action.NEXT)
        _command(game, Action.START if position == 1 else Action.NEXT)
        for player, value in answers.items():
            playing.submit_answer(
                player, position=position, value=value, received_at=timezone.now()
            )
        _command(game, Action.CLOSE)
    _command(game, Action.END)
    return game


def _command(game: Game, action: Action) -> None:
    game.refresh_from_db()
    hosting.run_command(game.pk, action, seen_version=game.state_version)
    game.refresh_from_db()


def finished_game(teacher: User) -> Game:
    """Alice: right, then wrong accents. Bob: wrong, then silent."""
    game = make_game(teacher, {}, TEXT, {})
    alice, _ = add_player(game, "Alice")
    bob, _ = add_player(game, "Bob")
    return play(game, {alice: 2, bob: 1}, {alice: "ete"})


def cells(content: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(content.decode("utf-8-sig")), delimiter=";"))


class TestDomain:
    def test_percent_rounds_half_up(self) -> None:
        assert [to_percent(Decimal(x)) for x in ("0", "0.125", "0.665", "1")] == [0, 13, 67, 100]

    def test_hardest_ignores_perfect_questions(self) -> None:
        rates = [Rate(str(percent), percent, 1, 1) for percent in (100, 50, 0, 90, 80, 70, 60)]
        assert [rate.percent for rate in hardest(rates)] == [0, 50, 60, 70, 80]

    @pytest.mark.parametrize("cell", ["=1+1", "+1", "-1", "@SUM(A1)", "\t=1", "\r=1", "  =1"])
    def test_formulas_are_neutralised(self, cell: str) -> None:
        assert neutralise(cell) == f"'{cell}"

    def test_ordinary_text_is_unchanged(self) -> None:
        assert neutralise("Aujourd'hui = demain - 1") == "Aujourd'hui = demain - 1"

    def test_school_year_starts_in_august(self) -> None:
        assert current_school_year(date(2026, 7, 31)) == 2025
        assert current_school_year(date(2026, 8, 1)) == 2026


@pytest.mark.django_db
class TestClassrooms:
    def test_create_edit_delete(self, teacher_client: Client, teacher: User) -> None:
        url = reverse("classrooms:list")
        year = current_school_year(timezone.localdate())
        data = {"name": "9e B", "start_year": year}
        assert "La classe est créée." in teacher_client.post(url, data, follow=True).text
        assert "existe déjà" in teacher_client.post(url, data).text
        assert teacher_client.post(url, data | {"start_year": 1999}).status_code == 200
        classroom = Classroom.objects.get()
        assert classroom.teacher == teacher

        edit = reverse("classrooms:edit", args=[classroom.pk])
        assert "9e B" in teacher_client.get(edit).text
        teacher_client.post(edit, data | {"name": "9e C"})
        classroom.refresh_from_db()
        assert str(classroom) == f"9e C ({year}-{year + 1})"

        delete = reverse("classrooms:delete", args=[classroom.pk])
        assert "Supprimer la classe" in teacher_client.get(delete).text
        teacher_client.post(delete)
        assert not Classroom.objects.exists()

    def test_old_year_can_be_kept(self, teacher_client: Client, teacher: User) -> None:
        old = Classroom.objects.create(name="Ancienne", start_year=2021, teacher=teacher)
        edit = reverse("classrooms:edit", args=[old.pk])
        teacher_client.post(edit, {"name": "Renommée", "start_year": 2021})
        old.refresh_from_db()
        assert old.name == "Renommée"

    def test_other_teachers_are_refused(
        self, other_client: Client, admin_client: Client, classroom: Classroom
    ) -> None:
        assert classroom.name not in other_client.get(reverse("classrooms:list")).text
        names = ["classrooms:edit", "classrooms:delete", "reports:classroom"]
        for name in [*names, "reports:classroom_csv"]:
            url = reverse(name, args=[classroom.pk])
            assert other_client.get(url).status_code == 404
            assert admin_client.get(url).status_code == 200
        assert other_client.post(reverse(names[1], args=[classroom.pk])).status_code == 404

    def test_database_refuses_impossible_years(self, teacher: User) -> None:
        with pytest.raises(IntegrityError), transaction.atomic():
            Classroom.objects.create(name="Test", start_year=26, teacher=teacher)


@pytest.mark.django_db
class TestLink:
    def test_choose_a_class_at_launch(
        self, teacher_client: Client, teacher: User, classroom: Classroom
    ) -> None:
        quiz = make_game(teacher).quiz
        assert quiz
        launch = reverse("games:launch", args=[quiz.pk])
        assert "Classe test (2026-2027)" in teacher_client.get(launch).text
        teacher_client.post(launch, {"mode": "classique", "classroom": classroom.pk})
        game = Game.objects.latest("pk")
        assert game.classroom == classroom
        assert (
            teacher_client.post(launch, {"mode": "classique", "classroom": 999}).status_code == 200
        )
        assert Game.objects.count() == 2

    def test_change_the_class_afterwards(
        self, teacher_client: Client, other_client: Client, teacher: User, classroom: Classroom
    ) -> None:
        game = finished_game(teacher)
        url = reverse("reports:change_classroom", args=[game.public_id])
        assert other_client.post(url, {"classroom": ""}).status_code == 404
        teacher_client.post(url, {"classroom": classroom.pk})
        game.refresh_from_db()
        assert game.classroom == classroom
        assert "existe plus" in teacher_client.post(url, {"classroom": 999}, follow=True).text
        classroom.delete()
        game.refresh_from_db()
        assert game.classroom is None

    def test_class_of_another_teacher_is_refused(
        self, admin_user: User, teacher: User, classroom: Classroom
    ) -> None:
        game = make_game(admin_user)
        with pytest.raises(BusinessError):
            hosting.link_classroom(game, classroom)
        assert game.quiz
        with pytest.raises(BusinessError):
            hosting.create_game(game.quiz, teacher=admin_user, classroom=classroom)


@pytest.mark.django_db
class TestReport:
    def test_rates(self, teacher: User) -> None:
        game = finished_game(teacher)
        report = build_report(Game.objects.all())
        assert report.total
        # Qualities: 1, 0, 0.5, 0. The silent answer counts, the third question was not played.
        assert (report.total.percent, report.total.answered, report.total.expected) == (38, 3, 4)
        assert [(rate.label, rate.percent) for rate in report.questions] == [
            ("Question 1", 50),
            ("Question 2", 25),
        ]
        assert report.hardest[0].label == "Question 2"
        assert [(rate.label, rate.percent) for rate in report.topics] == [("Articles", 38)]
        assert [(rate.label, rate.percent) for rate in report.levels] == [("A1", 38)]
        results = [(row.label, row.rank, row.percent) for row in player_results(game)]
        assert results == [("Alice", 1, 75), ("Bob", 2, 0)]

    def test_who_counts(self, teacher: User) -> None:
        game = make_game(teacher)
        alice, _ = add_player(game, "Alice")
        add_player(game, "Absent", connected=False)
        late, _ = add_player(game, "Revenu", connected=False)
        removed, _ = add_player(game, "Exclu")
        _command(game, Action.START)
        now = timezone.now()
        for player in (alice, late, removed):
            playing.submit_answer(player, position=1, value=2, received_at=now)
        _command(game, Action.CLOSE)
        hosting.remove_player(game.pk, removed.pk)
        add_player(game, "Trop tard")
        _command(game, Action.END)
        total = build_report(Game.objects.all()).total
        assert total
        assert (total.percent, total.expected) == (100, 2)
        assert {row.label for row in player_results(game)} == {
            "Alice",
            "Absent",
            "Revenu",
            "Trop tard",
        }

    def test_same_question_in_two_games_is_one_line(
        self, teacher_client: Client, teacher: User, classroom: Classroom
    ) -> None:
        first = make_game(teacher)
        assert first.quiz
        second = hosting.create_game(first.quiz, teacher=teacher)
        for game, value in ((first, 2), (second, 1)):
            player, _ = add_player(game, "Alice")
            hosting.link_classroom(play(game, {player: value}), classroom)
        report = build_report(Game.objects.all())
        assert [(rate.percent, rate.expected) for rate in report.questions] == [(50, 2)]
        page = teacher_client.get(reverse("reports:classroom", args=[classroom.pk])).text
        assert "peu de réponses" in page
        assert page.count("Quiz test</a>") == 2

    def test_pages_without_result(
        self, teacher_client: Client, teacher: User, classroom: Classroom
    ) -> None:
        url = reverse("reports:classroom", args=[classroom.pk])
        assert "Aucun résultat pour cette classe" in teacher_client.get(url).text
        game = make_game(teacher)
        url = reverse("reports:game", args=[game.public_id])
        assert teacher_client.get(url).status_code == 404
        _command(game, Action.END)
        assert "Aucune question n'a été jouée" in teacher_client.get(url).text

    def test_only_the_teacher_and_administrators_see_it(
        self, teacher_client: Client, admin_client: Client, other_client: Client, teacher: User
    ) -> None:
        game = finished_game(teacher)
        for name in ("game", "game_questions", "game_players"):
            url = reverse(f"reports:{name}", args=[game.public_id])
            assert teacher_client.get(url).status_code == 200
            assert admin_client.get(url).status_code == 200
            assert other_client.get(url).status_code == 404
            assert Client().get(url).status_code == 302

    def test_exports(self, teacher_client: Client, teacher: User, classroom: Classroom) -> None:
        game = make_game(teacher, {"statement": "=HYPERLINK(1)"})
        player, _ = add_player(game, "@Alice")
        hosting.link_classroom(play(game, {player: 2}), classroom)
        expected = ["'=HYPERLINK(1)", "qcm", "A1", "Articles", "1", "1", "100", "0", "0", ""]
        for url in (
            reverse("reports:game_questions", args=[game.public_id]),
            reverse("reports:classroom_csv", args=[classroom.pk]),
        ):
            assert cells(teacher_client.get(url).content)[1] == expected
        response = teacher_client.get(reverse("reports:game_players", args=[game.public_id]))
        assert response.headers["Content-Disposition"].startswith('attachment; filename="joueurs-')
        assert cells(response.content)[1][:2] == ["1", "'@Alice"]


@pytest.mark.django_db
class TestAnonymisation:
    def test_after_the_retention_period(self, teacher_client: Client, teacher: User) -> None:
        # One pupil already uses a name that anonymisation gives to somebody else.
        game = make_game(teacher, TEXT)
        first, _ = add_player(game, "Joueur 2")
        second, _ = add_player(game, "Alice")
        play(game, {first: "été", second: "mon adresse"})
        before = build_report(Game.objects.all())
        now = timezone.now()

        assert anonymise_old_games(now=now + timedelta(days=29)) == 0
        assert anonymise_old_games(now=now + timedelta(days=31)) == 1
        assert anonymise_old_games(now=now + timedelta(days=31)) == 0
        names = Player.objects.order_by("pk").values_list("nickname", flat=True)
        assert list(names) == ["Joueur 1", "Joueur 2"]
        assert set(Answer.objects.values_list("value", flat=True)) == {""}
        assert build_report(Game.objects.all()) == before
        page = teacher_client.get(reverse("reports:game", args=[game.public_id])).text
        assert "Les noms de joueur ont été remplacés" in page
        assert "Alice" not in page

    def test_period_is_a_setting(self, teacher: User) -> None:
        finished_game(teacher)
        SiteSettings.objects.update_or_create(pk=1, defaults={"nickname_retention_days": 2})
        assert anonymise_old_games(now=timezone.now() + timedelta(days=3)) == 1

    def test_running_games_are_left_alone(self, teacher: User) -> None:
        make_game(teacher)
        assert anonymise_old_games(now=timezone.now() + timedelta(days=99)) == 0


@pytest.mark.django_db
def test_history_has_pages(
    teacher_client: Client, teacher: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("apps.games.views.teacher.HISTORY_PAGE_SIZE", 1)
    first = make_game(teacher)
    assert first.quiz
    second = hosting.create_game(first.quiz, teacher=teacher)
    for game in (first, second):
        _command(game, Action.END)
    assert "Page 1 sur 2" in teacher_client.get(reverse("games:list")).text


def test_backup_forgets_names_that_would_become_too_old(teacher: User) -> None:
    recent, older = make_game(teacher), make_game(teacher, {"statement": "Autre"})
    for game, days in ((recent, 10), (older, 20)):
        add_player(game, "Alice")
        play(game)
        Game.objects.filter(pk=game.pk).update(finished_at=timezone.now() - timedelta(days=days))
    with pytest.raises(CommandError, match="not a copy"):
        call_command("anonymise_backup", days=14)
    assert not Player.objects.exclude(nickname="Alice").exists()

    # Names are kept 30 days: this backup lives 14 days more, and the older game is 20 days old.
    with patch.dict(connection.settings_dict, NAME="backup_copy"):
        call_command("anonymise_backup", days=14)
    assert Player.objects.get(game=recent).nickname == "Alice"
    assert Player.objects.get(game=older).nickname == "Joueur 1"
