"""Modes, choice of the questions, awards, private results and the goal of the class."""

import json
from collections import Counter
from fractions import Fraction
from random import Random
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.http import QueryDict
from django.test import Client

from apps.accounts.models import User
from apps.games.domain import feedback
from apps.games.domain.awards import Record, give_awards, longest_streak, progress
from apps.games.domain.feedback import Played
from apps.games.domain.mixing import MAX_IN_A_ROW, choose_places, mix_kinds
from apps.games.domain.modes import Mode, weights_for
from apps.games.domain.scoring import Weights
from apps.games.domain.states import Action, State
from apps.games.forms import LaunchForm
from apps.games.models import Game, Player
from apps.games.selectors import awards_of, personal_state, public_state
from apps.games.services import hosting
from apps.questions.domain.drawing import Candidate
from tests.factories import add_player, make_game
from tests.test_game_services import TEXT, answer, command


def longest_run(kinds: list[str]) -> int:
    longest = run = 0
    last = ""
    for kind in kinds:
        run = run + 1 if kind == last else 1
        last = kind
        longest = max(longest, run)
    return longest


# Choice and order of the questions


def test_ten_questions_are_drawn_from_every_kind() -> None:
    kinds = ["qcm"] * 20 + ["texte"] * 5 + ["ordre"] * 2
    quiz = [Candidate(9, "A1", 1, kind) for kind in kinds]
    places = choose_places(quiz, 10, Random(1).shuffle)
    assert len(set(places)) == 10
    assert places == sorted(places)
    assert Counter(kinds[place] for place in places) == {"qcm": 4, "texte": 4, "ordre": 2}
    assert choose_places(quiz, 0, Random(1).shuffle) == list(range(27))
    assert choose_places(quiz[:3], 10, Random(1).shuffle) == [0, 1, 2]


def test_the_number_is_shared_between_levels_and_topics() -> None:
    quiz = [Candidate(0, "A1", 1, "qcm")] * 20 + [Candidate(0, "A1", 2, "qcm")] * 4
    quiz += [Candidate(0, "B1", 3, "qcm")] * 6
    drawn = choose_places(quiz, 12, Random(1).shuffle)
    assert Counter(quiz[place].topic for place in drawn) == {1: 3, 2: 3, 3: 6}


def test_a_kind_never_comes_more_than_three_times_in_a_row() -> None:
    random = Random(5)
    for _ in range(400):
        kinds = random.choices(
            ["qcm", "texte", "ordre"], weights=[6, 2, 1], k=random.randint(1, 16)
        )
        order = mix_kinds(range(len(kinds)), kinds)
        assert sorted(order) == list(range(len(kinds)))
        most = Counter(kinds).most_common(1)[0][1]
        if most <= MAX_IN_A_ROW * (len(kinds) - most + 1):
            assert longest_run([kinds[place] for place in order]) <= MAX_IN_A_ROW


def test_a_good_order_is_kept() -> None:
    assert mix_kinds(range(5), ["qcm", "qcm", "texte", "qcm", "texte"]) == [0, 1, 2, 3, 4]
    assert mix_kinds(range(5), ["qcm"] * 5) == [0, 1, 2, 3, 4]


# Awards


def record(*values: float, start: int = 1, team: int | None = None) -> Record:
    return Record({start + n: Fraction(value) for n, value in enumerate(values)}, team)


def awards(records: dict[str, Record], count: int = 10) -> dict[str, list[str]]:
    return {item.title: item.winners for item in give_awards(records, question_count=count)}


def test_each_player_has_at_most_one_award() -> None:
    found = awards(
        {
            "Alice": record(*[1] * 10),
            "Bob": record(1, 1, 1, 1, 0, 1, 1, 0, 1, 1),
            "Chloé": record(0, 0, 1, 0, 0, 1, 1, 0, 1, 1),
        }
    )
    assert found == {"Précision": ["Alice"], "Belle série": ["Bob"], "Belle progression": ["Chloé"]}


def test_equal_results_share_an_award() -> None:
    found = awards({"Alice": record(1, 1, 1, 1, 0), "Bob": record(0, 1, 1, 1, 1)}, 5)
    assert found == {"Précision": ["Alice", "Bob"]}


def test_a_late_player_is_judged_on_their_own_questions() -> None:
    late = record(1, 1, 1, 1, 1, start=6)
    assert awards({"Alice": record(*[1] * 9, 0), "Tard": late})["Précision"] == ["Tard"]
    # Half of the game is needed: five questions out of twenty say too little.
    assert "Tard" not in str(awards({"Alice": record(*[1] * 19, 0), "Tard": late}, 20))


def test_no_award_below_five_questions_or_for_a_weak_result() -> None:
    assert awards({"Alice": record(1, 1, 1, 1)}, 4) == {}
    assert awards({"Alice": record(0, 0, 1, 0, 0)}, 5) == {}


def test_team_spirit_goes_to_answers_that_the_team_needed() -> None:
    found = awards(
        {
            "Alice": record(1, 1, 1, 1, 1, 1, team=1),
            "Bob": record(0, 1, 0, 1, 0, 0, team=1),
            "Chloé": record(0, 0, 0, 0, 0, 0, team=1),
            "David": record(1, 1, 1, 1, 0, 0, team=2),
        },
        6,
    )
    # Alice has her award already. Bob never helped alone often enough, David plays alone.
    assert found == {"Précision": ["Alice"], "Belle série": ["David"]}
    helper = {
        "Alice": record(0, 0, 1, 0, 1, 0, team=1),
        "Bob": record(1, 1, 0, 0, 0, 1, team=1),
        "Chloé": record(1, 1, 0, 1, 1, 1, team=2),
        "David": record(1, 1, 1, 0, 1, 1, team=2),
    }
    assert awards(helper, 6)["Esprit d'équipe"] == ["Bob"]


def test_streak_and_progress() -> None:
    values = [Fraction(n) for n in (1, 1, 0, 1, 1, 1)]
    assert longest_streak(values) == 3
    assert progress(values) == Fraction(1, 3)
    assert progress(values[:1]) == 0


# What a player reads


def played(*rows: tuple[str, float]) -> list[Played]:
    return [Played("A1", topic, 1, Fraction(quality), True) for topic, quality in rows]


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([("A", 1), ("A", 1)], "Tes 2 réponses sont justes."),
        ([("A", 1)] * 5, "Tu as tout réussi !"),
        ([("A", 1), ("B", 1), ("C", 1), ("D", 0)], "Tu as donné 3 bonnes réponses de suite."),
        ([("A", 0), ("B", 0), ("C", 1), ("D", 1)], "Tu as mieux réussi la fin que le début."),
        ([("A", 1), ("B", 0), ("A", 1)], "Tu as tout juste sur le thème « A »."),
        ([("A", 1), ("B", 0)], "Tu as trouvé 1 bonne réponse."),
        ([("A", 0.5), ("B", 0)], "Tu connais des mots : il reste les accents à revoir."),
        ([("A", 0)], "Tu as essayé toutes les questions."),
        ([], "Tu as suivi la partie avec la classe."),
    ],
)
def test_the_fact_is_positive_and_true(rows: list[tuple[str, float]], expected: str) -> None:
    assert feedback.positive_fact(played(*rows)).replace("\u00a0", " ") == expected


def test_the_weakest_topics_come_first() -> None:
    rows = played(("A", 1), ("B", 0), ("C", 0.5), ("B", 0), ("D", 0), ("E", 0.5))
    assert [item.topic for item in feedback.topics_to_review(rows)] == ["B", "D", "C"]


def test_only_the_top_half_sees_its_rank_at_the_end() -> None:
    assert [feedback.may_see_rank(rank, 4) for rank in (1, 2, 3, 4)] == [True, True, False, False]
    assert feedback.may_see_rank(1, 1)
    assert [feedback.shown_rows(count, most=5) for count in (1, 5, 7, 8, 30)] == [3, 3, 4, 4, 5]


# Whole games


def play(game: Game, *answers: dict[Player, Any]) -> None:
    """Each dictionary holds the answers to one question."""
    command(game, Action.START)
    for position, given in enumerate(answers, start=1):
        for player, value in given.items():
            answer(player, value, position=position, after=0)
        command(game, Action.CLOSE)
        command(game, Action.NEXT)
        if game.state == State.LEADERBOARD and position < len(answers):
            command(game, Action.NEXT)


@pytest.mark.django_db
def test_end_of_a_game(teacher: User) -> None:
    game = make_game(teacher, *[{}] * 5)
    alice, bob, chloe = (add_player(game, name)[0] for name in ("Alice", "Bob", "Chloé"))
    play(
        game,
        {alice: 2, bob: 1, chloe: 1},
        {alice: 2, bob: 1, chloe: 1},
        *[{alice: 2, bob: 2, chloe: 1}] * 3,
    )
    state = public_state(game.pk)
    assert state["goal"] == {"percent": 53, "target": 70, "is_reached": False}
    assert "awards" not in state
    # Chloé is third of three: she reads her place, and how far the next one is.
    third = personal_state(chloe.pk, game.state, 5)
    assert (third["rank"], third["previous_rank"]) == (3, 3)
    assert third["points_to_next"] == Player.objects.get(pk=bob.pk).score
    assert (third["right_count"], third["played_count"]) == (0, 5)

    command(game, Action.NEXT)
    state = public_state(game.pk)
    assert [(item["title"], item["winners"][0]["nickname"]) for item in state["awards"]] == [
        ("Précision", "Alice"),
        ("Belle série", "Bob"),
    ]
    # At the end she reads no last place.
    third = personal_state(chloe.pk, game.state, 5)
    assert not {"rank", "previous_rank"} & set(third)
    assert third["points_to_next"] > 0
    review = personal_state(bob.pk, game.state, 5)["review"]
    assert review["fact"] == "Tu as donné 3 bonnes réponses de suite."
    assert [(row["level"], row["name"]) for row in review["topics"]] == [("A1", "Articles")]
    assert review["topics"][0]["id"]
    assert "questions" not in review


@pytest.mark.django_db
def test_removed_and_absent_players_do_not_count(teacher: User) -> None:
    game = make_game(teacher, *[{}] * 5)
    alice, _ = add_player(game, "Alice")
    bob, _ = add_player(game, "Bob")
    add_player(game, "Absent", connected=False)
    play(game, *[{alice: 2, bob: 2}] * 5)
    hosting.remove_player(game.pk, bob.pk)
    assert public_state(game.pk)["goal"]["percent"] == 100
    assert [[player.nickname for player in item.winners] for item in awards_of(game)] == [["Alice"]]


@pytest.mark.django_db
def test_precision_ignores_speed(teacher: User) -> None:
    quiz = make_game(teacher).quiz
    assert quiz
    game = hosting.create_game(quiz, teacher=teacher, mode=Mode.PRECISION)
    quick, _ = add_player(game, "Rapide")
    slow, _ = add_player(game, "Lente")
    command(game, Action.START)
    answer(quick, 2, after=0)
    answer(slow, 2, after=9)
    command(game, Action.CLOSE)
    assert set(Player.objects.filter(game=game).values_list("score", flat=True)) == {1000}
    with pytest.raises(IntegrityError), transaction.atomic():
        Game.objects.filter(pk=game.pk).update(weight_speed=300, weight_base=500)


def test_weights_still_make_a_thousand() -> None:
    weights = weights_for(Mode.EVALUATION, Weights(500, 300, 200))
    assert weights == Weights(800, 0, 200)
    assert weights_for(Mode.EQUIPES, Weights(500, 300, 200)).speed == 300


@pytest.mark.django_db
def test_assessment_keeps_the_answers_until_the_end(teacher: User) -> None:
    quiz = make_game(teacher, {"explanation": "Explication secrète"}, TEXT).quiz
    assert quiz
    game = hosting.create_game(quiz, teacher=teacher, mode=Mode.EVALUATION)
    alice, _ = add_player(game, "Alice")
    command(game, Action.START)
    answer(alice, 1, after=0)
    command(game, Action.CLOSE)
    everything = json.dumps(
        [public_state(game.pk), personal_state(alice.pk, game.state, 1)], ensure_ascii=False
    )
    for secret in ("secrète", "solution", "quality", "score", "rank", "points"):
        assert secret not in everything
    # No leaderboard between two questions.
    command(game, Action.NEXT)
    assert (game.state, game.current_position) == (State.QUESTION_OPEN, 2)
    answer(alice, "été", position=2, after=0)
    command(game, Action.CLOSE)
    command(game, Action.NEXT)
    assert game.state == State.FINISHED
    state = public_state(game.pk)
    assert not {"leaderboard", "awards", "goal"} & set(state)
    me = personal_state(alice.pk, game.state, 2)
    assert "rank" not in me
    assert [
        (row["quality"], row["answer"], row["solution"]) for row in me["review"]["questions"]
    ] == [(0.0, "Choix A", "Choix B"), (1.0, "été", "été")]


@pytest.mark.django_db
def test_launch_form_ignores_the_options_of_other_modes(teacher: User) -> None:
    data = QueryDict("mode=precision&team_count=3&is_shuffled=on&question_count=10")
    form = LaunchForm(data, teacher=teacher, available=40)
    assert form.is_valid()
    assert form.cleaned_data == {
        "mode": Mode.PRECISION,
        "team_count": 0,
        "is_shuffled": False,
        "question_count": 10,
        "auto_seconds": 0,
        "classroom": None,
    }


@pytest.mark.django_db
def test_a_long_quiz_is_cut_to_ten_questions(teacher: User, teacher_client: Client) -> None:
    quiz = make_game(teacher, *[{}] * 12).quiz
    assert quiz
    launch = f"/quiz/{quiz.pk}/lancer/"
    teacher_client.post(launch, {"mode": "classique"})
    assert Game.objects.latest("pk").questions.count() == 10
    teacher_client.post(launch, {"mode": "evaluation", "whole_quiz": "on", "is_shuffled": "on"})
    game = Game.objects.latest("pk")
    assert (game.mode, game.questions.count()) == ("evaluation", 12)


@pytest.mark.django_db
def test_the_card_at_the_end(teacher: User) -> None:
    game = make_game(teacher, *[{}] * 5)
    names = ("Alice", "Bob", "Chloé", "David", "Emma")
    alice, bob, chloe, david, emma = (add_player(game, name)[0] for name in names)
    play(game, *[{alice: 2, bob: 2, chloe: 2, david: 2, emma: 1}] * 5)
    for player, score in ((alice, 50), (bob, 40), (chloe, 30), (david, 20), (emma, 0)):
        Player.objects.filter(pk=player.pk).update(score=score)
    assert "ended_at" not in public_state(game.pk)
    assert "review" not in personal_state(alice.pk, game.state, 5)
    command(game, Action.NEXT)
    assert public_state(game.pk)["ended_at"]
    cards = {
        player.nickname: personal_state(player.pk, game.state, 5)["celebration"]
        for player in (alice, bob, chloe, david, emma)
    }
    assert [card["group"] for card in cards.values()] == ["winner"] * 3 + ["good", "warm"]
    assert cards["David"]["title"] == "Très beau résultat\N{NO-BREAK SPACE}!"
    assert [card.get("place") for card in cards.values()] == [1, 2, 3, None, None]
    assert "Articles" in cards["Emma"]["next"]
    assert "place" not in personal_state(emma.pk, game.state, 5)["celebration"]


@pytest.mark.django_db
def test_nobody_wins_without_a_point(teacher: User) -> None:
    game = make_game(teacher)
    alice, _ = add_player(game, "Alice")
    command(game, Action.END)
    card = personal_state(alice.pk, game.state, 0)["celebration"]
    assert card["group"] == "warm"
