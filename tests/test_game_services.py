"""Rules of the live game, checked against the database."""

from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.core.models import BlockedWord
from apps.games import clock, presence
from apps.games.domain.states import Action, InvalidTransition, State
from apps.games.models import Answer, AnswerValue, Game, GameQuestion, Participation, Player
from apps.games.selectors import find_player, host_info, personal_state, public_state
from apps.games.services import hosting, limits, playing
from apps.games.services.playing import AnswerRefused
from apps.questions.domain.drafts import Kind
from apps.questions.models import ErrorReport, Question
from tests.factories import add_player, create_references, make_game
from tests.test_accounts_users import run_together

pytestmark = pytest.mark.django_db
TEXT = {
    "kind": Kind.TEXTE,
    "choices": (),
    "correct_choice": None,
    "answers": ("été",),
}


def command(game: Game, action: Action) -> None:
    game.refresh_from_db()
    hosting.run_command(game.pk, action, seen_version=game.state_version)
    game.refresh_from_db()


def answer(
    player: Player, value: AnswerValue, *, position: int = 1, after: float | None = None
) -> None:
    """Answer now, or a given number of seconds after the opening."""
    moment = timezone.now()
    if after is not None:
        opened = GameQuestion.objects.get(game=player.game_id, position=position).opened_at
        assert opened
        moment = opened + timedelta(seconds=after)
    playing.submit_answer(player, position=position, value=value, received_at=moment)


def refusal(action: Callable[[], object]) -> str:
    with pytest.raises(AnswerRefused) as caught:
        action()
    return caught.value.code


def deadline(game: Game) -> datetime:
    moment = game.questions.get(position=game.current_position).deadline
    assert moment
    return moment


def test_a_whole_game(teacher: User) -> None:
    game = make_game(teacher, {}, TEXT)
    quick, _ = add_player(game, "Rapide")
    slow, _ = add_player(game, "Lente")
    silent, _ = add_player(game, "Muet")

    command(game, Action.START)
    answer(quick, 2, after=0)
    answer(slow, 1, after=5)
    assert host_info(game.pk)["answered_count"] == 2
    command(game, Action.CLOSE)
    scores = dict(Player.objects.values_list("nickname", "score"))
    assert scores == {"Rapide": 1000, "Lente": 0, "Muet": 0}
    assert public_state(game.pk)["solution"]["distribution"] == [1, 1]

    command(game, Action.NEXT)
    assert public_state(game.pk)["leaderboard"][0]["nickname"] == "Rapide"
    command(game, Action.NEXT)
    assert game.current_position == 2
    answer(quick, "ete", position=2, after=0)
    answer(slow, "  Été ", position=2, after=0)
    command(game, Action.CLOSE)
    results = Participation.objects.filter(question__position=2)
    quality = {str(row.player): float(row.quality or 0) for row in results.select_related("player")}
    assert quality == {"Rapide": 0.5, "Lente": 1.0, "Muet": 0.0}
    # Exact, wrong accents, wrong. Players who stayed silent are not counted.
    assert public_state(game.pk)["solution"]["distribution"] == [1, 1, 0]

    command(game, Action.NEXT)
    command(game, Action.NEXT)
    assert game.state == State.FINISHED
    assert game.finished_at
    assert personal_state(silent.pk, game.state, 2)["points_to_next"] > 0
    with pytest.raises(InvalidTransition):
        command(game, Action.END)


def test_game_keeps_its_copy_of_the_question(teacher: User) -> None:
    game = make_game(teacher)
    add_player(game, "Alice")
    Question.objects.update(statement="Modifiée")
    command(game, Action.START)
    assert public_state(game.pk)["question"]["statement"] == "Question 1"


def test_answer_rules(teacher: User) -> None:
    game = make_game(teacher)
    player, _ = add_player(game, "Alice")
    command(game, Action.START)
    late, _ = add_player(game, "Retard")

    assert refusal(lambda: answer(late, 2)) == "not_eligible"
    assert personal_state(late.pk, game.state, 1)["is_playing"] is False
    for wrong in (3, 0, "2"):
        assert refusal(lambda value=wrong: answer(player, value)) == "invalid_message"  # type: ignore[misc]
    after_limit = game.questions.get().time_limit + 0.6
    assert refusal(lambda: answer(player, 2, after=after_limit)) == "answer_too_late"

    answer(player, 2)
    answer(player, 2)
    assert refusal(lambda: answer(player, 1)) == "already_answered"
    assert Answer.objects.get().value == 2


def test_answer_within_the_network_grace_counts(teacher: User) -> None:
    game = make_game(teacher)
    player, _ = add_player(game, "Alice")
    command(game, Action.START)
    answer(player, 2, after=game.questions.get().time_limit + 0.4)
    command(game, Action.CLOSE)
    player.refresh_from_db()
    assert player.score > 0


def test_answer_after_closing_is_refused(teacher: User) -> None:
    game = make_game(teacher)
    player, _ = add_player(game, "Alice")
    command(game, Action.START)
    command(game, Action.CLOSE)
    assert refusal(lambda: answer(player, 2)) == "answer_too_late"


def test_nothing_about_the_answer_leaves_before_closing(teacher: User) -> None:
    secret = "Explication secrète"
    game = make_game(teacher, TEXT | {"explanation": secret})
    player, _ = add_player(game, "Alice")
    command(game, Action.START)
    answer(player, "faux")
    sent = f"{public_state(game.pk)}{personal_state(player.pk, game.state, 1)}{host_info(game.pk)}"
    for word in ("été", secret, "solution", "quality", "points", "correct"):
        assert word not in sent
    assert Participation.objects.get().quality is None


def test_stale_and_impossible_commands(teacher: User) -> None:
    game = make_game(teacher)
    add_player(game, "Alice")
    with pytest.raises(InvalidTransition):
        command(game, Action.CLOSE)
    command(game, Action.START)
    with pytest.raises(hosting.StaleCommand):
        hosting.run_command(game.pk, Action.CLOSE, seen_version=game.state_version - 1)


def test_a_game_needs_a_player(teacher: User) -> None:
    with pytest.raises(InvalidTransition):
        command(make_game(teacher), Action.START)


def test_clock_closes_after_the_grace(teacher: User) -> None:
    game = make_game(teacher)
    add_player(game, "Alice")
    command(game, Action.START)
    limit = deadline(game)
    assert not hosting.close_if_due(game.pk, 1, now=limit + timedelta(milliseconds=400))
    assert hosting.close_if_due(game.pk, 1, now=limit + timedelta(milliseconds=500))
    assert not hosting.close_if_due(game.pk, 1, now=limit + timedelta(seconds=9))
    assert game.questions.get().close_reason == "deadline"


def test_clock_finds_due_questions(teacher: User) -> None:
    game = make_game(teacher)
    add_player(game, "Alice")
    command(game, Action.START)
    clock.close_due_questions()
    assert not game.questions.get().closed_at
    game.questions.update(deadline=timezone.now() - timedelta(seconds=1))
    clock.close_due_questions()
    assert game.questions.get().closed_at


def test_early_closing_waits_for_present_players_only(
    teacher: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    game = make_game(teacher)
    alice, _ = add_player(game, "Alice")
    bob, _ = add_player(game, "Bob")
    add_player(game, "Absent", connected=False)
    command(game, Action.START)
    answer(alice, 2)
    assert not hosting.close_if_everyone_answered(game.pk, 1)

    # Bob loses his connection: he keeps his place during the grace period, then no more.
    presence.mark_disconnected(game.pk, bob.pk, "test")
    clock.close_completed_questions()
    assert not game.questions.get().closed_at
    monkeypatch.setattr(presence, "GRACE_SECONDS", -1)
    presence.mark_disconnected(game.pk, bob.pk, "test")
    clock.close_completed_questions()
    assert game.questions.get().close_reason == "all_answered"


def test_removed_player_cannot_come_back(teacher: User) -> None:
    game = make_game(teacher)
    player, token = add_player(game, "Alice")
    assert find_player(token) == player
    hosting.remove_player(game.pk, player.pk)
    assert find_player(token) is None
    assert host_info(game.pk)["player_count"] == 0
    with pytest.raises(BusinessError, match="déjà pris"):
        playing.join_game(game, "alice")


def test_joining_rules(teacher: User, monkeypatch: pytest.MonkeyPatch) -> None:
    BlockedWord.objects.create(word="interdit")
    game = make_game(teacher)
    playing.join_game(game, "Élodie")
    refused = {"élodie": "déjà pris", "a": "2 à 20", "mot interdit": "pas accepté"}
    for nickname, reason in refused.items():
        with pytest.raises(BusinessError, match=reason):
            playing.join_game(game, nickname)
    hosting.set_entry_locked(game.pk, locked=True)
    with pytest.raises(BusinessError, match="L'entrée est fermée"):
        playing.join_game(game, "Alice")
    hosting.set_entry_locked(game.pk, locked=False)
    monkeypatch.setattr(limits, "TEACHER_PLAYERS", 1)
    with pytest.raises(BusinessError, match="complète"):
        playing.join_game(game, "Alice")
    command(game, Action.END)
    with pytest.raises(BusinessError, match="terminée"):
        playing.join_game(game, "Alice")


def test_ending_during_a_question_cancels_it(teacher: User) -> None:
    game = make_game(teacher)
    player, _ = add_player(game, "Alice")
    command(game, Action.START)
    answer(player, 2)
    command(game, Action.END)
    player.refresh_from_db()
    assert (game.questions.get().close_reason, player.score) == ("cancelled", 0)


def test_idle_games_end(teacher: User) -> None:
    game = make_game(teacher)
    now = timezone.now()
    assert hosting.end_idle_games(now=now + timedelta(minutes=59)) == 0
    assert hosting.end_idle_games(now=now + timedelta(minutes=61)) == 1
    game.refresh_from_db()
    assert game.state == State.FINISHED


def test_feedback_and_report_only_after_closing(teacher: User) -> None:
    game = make_game(teacher)
    player, _ = add_player(game, "Alice")
    command(game, Action.START)
    playing.save_feedback(player, position=1, understood=True)
    with pytest.raises(BusinessError):
        playing.report_game_question(player, position=1, comment="")
    assert host_info(game.pk)["understood_count"] == 0

    command(game, Action.CLOSE)
    playing.save_feedback(player, position=1, understood=False)
    playing.report_game_question(player, position=1, comment="Erreur test")
    assert host_info(game.pk)["to_review_count"] == 1
    assert ErrorReport.objects.get().comment == "Erreur test"


def test_empty_quiz_cannot_be_played(teacher: User) -> None:
    game = make_game(teacher)
    Question.objects.all().update(status="archived")
    assert game.quiz
    with pytest.raises(BusinessError, match="aucune question"):
        hosting.create_game(game.quiz, teacher=teacher)


def test_a_used_pin_is_replaced(teacher: User, monkeypatch: pytest.MonkeyPatch) -> None:
    pins = iter(["111111", "111111", "222222"])
    monkeypatch.setattr(hosting, "generate_pin", lambda: next(pins))
    first = make_game(teacher)
    assert first.quiz
    assert hosting.create_game(first.quiz, teacher=teacher).pin == "222222"
    monkeypatch.setattr(hosting, "generate_pin", lambda: "111111")
    with pytest.raises(BusinessError, match="Aucun code PIN"):
        hosting.create_game(first.quiz, teacher=teacher)


@pytest.mark.django_db(transaction=True)
class TestAtTheSameTime:
    """Real threads and commits, because locks are the subject."""

    @pytest.fixture
    def game(self, teacher: User) -> Game:
        create_references()
        return make_game(teacher)

    def test_two_closings_grade_once(self, game: Game) -> None:
        player, _ = add_player(game, "Alice")
        command(game, Action.START)
        answer(player, 2, after=0)
        late = deadline(game) + timedelta(seconds=1)
        closings: list[Callable[[], object]] = [
            lambda: hosting.close_if_due(game.pk, 1, now=late)
        ] * 3
        closings += [lambda: hosting.close_if_everyone_answered(game.pk, 1)] * 3
        assert sorted(run_together(closings), key=bool) == [False] * 5 + [True]
        player.refresh_from_db()
        assert player.score == 1000

    def test_one_answer_per_player(self, game: Game) -> None:
        player, _ = add_player(game, "Alice")
        command(game, Action.START)

        def attempt(value: int) -> str:
            try:
                answer(player, value)
            except AnswerRefused as refused:
                return refused.code
            return "saved"

        results = run_together([lambda n=n: attempt(n % 2 + 1) for n in range(6)])  # type: ignore[misc]
        assert sorted(results) == ["already_answered"] * 3 + ["saved"] * 3  # type: ignore[type-var]
        assert Answer.objects.count() == 1

    def test_nickname_is_taken_once(self, game: Game) -> None:
        results = run_together([lambda: playing.join_game(game, "Alice")] * 4)
        assert sum(isinstance(result, str) for result in results) == 1

    def test_answers_and_closing_never_lose_a_point(self, game: Game) -> None:
        players = [add_player(game, f"Joueur {n}")[0] for n in range(6)]
        command(game, Action.START)

        def attempt(player: Player) -> bool:
            try:
                answer(player, 2, after=0)
            except AnswerRefused:
                return False
            return True

        def close() -> None:
            hosting.close_if_due(game.pk, 1, now=deadline(game) + timedelta(seconds=1))

        operations: list[Callable[[], object]] = [
            lambda player=player: attempt(player)  # type: ignore[misc]
            for player in players
        ]
        results = run_together([*operations[:3], close, *operations[3:]])
        accepted = sum(result is True for result in results)
        assert Player.objects.filter(score__gt=0).count() == accepted == Answer.objects.count()
