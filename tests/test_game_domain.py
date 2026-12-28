from fractions import Fraction

import pytest

from apps.games.domain.nicknames import clean_nickname, nickname_key, nickname_problem
from apps.games.domain.scoring import Weights, compute_points, compute_ranks, compute_speed
from apps.games.domain.states import Action, InvalidTransition, State, next_state
from apps.questions.domain.checking import check_choice, check_text

WEIGHTS = Weights(600, 250, 150)
HALF = Fraction(1, 2)


@pytest.mark.parametrize(
    ("quality", "elapsed", "accuracy", "expected"),
    [
        # The four cases of the specification.
        (Fraction(1), 5_000, Fraction(1), 938),
        (HALF, 10_000, HALF, 400),
        (Fraction(1), 0, HALF, 925),
        (Fraction(0), 0, Fraction(1), 0),
        # Limits.
        (Fraction(1), 0, Fraction(1), 1000),
        (Fraction(1), 20_000, Fraction(1), 750),
        (Fraction(1), 20_400, Fraction(1), 750),
    ],
)
def test_points(quality: Fraction, elapsed: int, accuracy: Fraction, expected: int) -> None:
    speed = compute_speed(elapsed, 20_000)
    assert compute_points(quality, speed, accuracy, WEIGHTS) == expected


def test_speed_stays_between_0_and_1() -> None:
    assert compute_speed(-50, 20_000) == 1
    assert compute_speed(5_000, 20_000) == Fraction(3, 4)
    assert compute_speed(99_000, 20_000) == 0


def test_equal_scores_share_a_rank() -> None:
    assert compute_ranks({"a": 5, "b": 9, "c": 9, "d": 1}) == {"a": 3, "b": 1, "c": 1, "d": 4}


@pytest.mark.parametrize(
    ("answer", "accepted", "expected"),
    [
        ("été", ["été"], 1),
        ("  ÉTÉ ! ", ["été"], 1),
        ("e\u0301te\u0301", ["été"], 1),
        ("l’école", ["l'école"], 1),
        ("vingt   et un", ["vingt et un"], 1),
        ("deux", ["un", "deux"], 1),
        ("ça va\u00a0?", ["Ça va ?"], 1),
        ("ete", ["été"], HALF),
        ("etè", ["été"], HALF),
        ("soeur", ["sœur"], HALF),
        ("francais", ["français"], HALF),
        ("étés", ["été"], 0),
        ("", ["été"], 0),
        ("...", ["..."], 0),
    ],
)
def test_text_answers(answer: str, accepted: list[str], expected: Fraction) -> None:
    assert check_text(answer, accepted, strict_accents=False) == expected


def test_strict_accents() -> None:
    assert check_text("ou", ["où"], strict_accents=True) == 0
    assert check_text("Où", ["où"], strict_accents=True) == 1


def test_choice() -> None:
    assert check_choice(2, 2) == 1
    assert check_choice(1, 2) == 0


ALLOWED: dict[tuple[State, Action], tuple[State, State]] = {
    (State.LOBBY, Action.START): (State.QUESTION_OPEN, State.QUESTION_OPEN),
    (State.QUESTION_OPEN, Action.CLOSE): (State.QUESTION_CLOSED, State.QUESTION_CLOSED),
    (State.QUESTION_CLOSED, Action.NEXT): (State.LEADERBOARD, State.LEADERBOARD),
    (State.LEADERBOARD, Action.NEXT): (State.QUESTION_OPEN, State.FINISHED),
    **{
        (state, Action.END): (State.FINISHED, State.FINISHED)
        for state in State
        if state != State.FINISHED
    },
}


@pytest.mark.parametrize("state", State)
@pytest.mark.parametrize("action", Action)
def test_every_transition(state: State, action: Action) -> None:
    expected = ALLOWED.get((state, action))
    for index, remain in enumerate((True, False)):
        if expected:
            assert next_state(state, action, questions_remain=remain) == expected[index]
        else:
            with pytest.raises(InvalidTransition):
                next_state(state, action, questions_remain=remain)


def test_nickname_cleaning() -> None:
    assert clean_nickname("  Léa \u200b  B ") == "Léa B"
    assert nickname_key("LÉA b") == nickname_key("léa B")


@pytest.mark.parametrize(
    ("nickname", "is_accepted"),
    [
        ("Léa", True),
        ("Zo", True),
        ("x" * 20, True),
        ("x", False),
        ("x" * 21, False),
        ("!!!", False),
        ("Motinterdit", False),
        ("MÔTINTERDIT 7", False),
        ("mot_interdit", False),
        ("m.o.t.interdit", False),
        ("motinterdits", True),
        ("gros mot ici", False),
        ("gros motard", True),
    ],
)
def test_nickname_rules(nickname: str, is_accepted: bool) -> None:
    problem = nickname_problem(nickname, ["motinterdit", "gros mot", "7"])
    assert (problem is None) == is_accepted
