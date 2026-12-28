"""The states of a live game and the only allowed ways to move between them."""

from enum import StrEnum


class State(StrEnum):
    LOBBY = "LOBBY"
    QUESTION_OPEN = "QUESTION_OPEN"
    QUESTION_CLOSED = "QUESTION_CLOSED"
    LEADERBOARD = "LEADERBOARD"
    FINISHED = "FINISHED"


class Action(StrEnum):
    START = "start"
    CLOSE = "close"
    NEXT = "next"
    END = "end"


class InvalidTransition(Exception):  # noqa: N818 - reads better as a refusal than as an error
    pass


def next_state(
    state: State, action: Action, *, questions_remain: bool, has_leaderboard: bool = True
) -> State:
    following = State.QUESTION_OPEN if questions_remain else State.FINISHED
    match state, action:
        case State.FINISHED, _:
            raise InvalidTransition(f"{state} -> {action}")
        case _, Action.END:
            return State.FINISHED
        case State.LOBBY, Action.START:
            return State.QUESTION_OPEN
        case State.QUESTION_OPEN, Action.CLOSE:
            return State.QUESTION_CLOSED
        case State.QUESTION_CLOSED, Action.NEXT:
            return State.LEADERBOARD if has_leaderboard else following
        case State.LEADERBOARD, Action.NEXT:
            return following
        case _:
            raise InvalidTransition(f"{state} -> {action}")
