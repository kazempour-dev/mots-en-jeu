"""Schemas of every message that a browser may send. See docs/protocol.md."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, TypeAdapter

from apps.games.domain.fun import Avatar, Reaction
from apps.questions.domain.drafts import MAX_ANSWER, MAX_WORDS

MAX_MESSAGE_LENGTH = 4096
Position = Annotated[StrictInt, Field(ge=1, le=1000)]
Version = Annotated[StrictInt, Field(ge=1, le=1_000_000)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Message(_Strict):
    v: Literal[1]


class Empty(_Strict):
    pass


class PingData(_Strict):
    client_time: float = Field(allow_inf_nan=False)


class Ping(_Message):
    type: Literal["ping"]
    data: PingData


class StateRequest(_Message):
    type: Literal["state.request"]
    data: Empty


class AnswerData(_Strict):
    question: Position
    value: (
        StrictInt
        | Annotated[StrictStr, Field(min_length=1, max_length=MAX_ANSWER)]
        | Annotated[list[StrictInt], Field(min_length=2, max_length=MAX_WORDS)]
    )


class AnswerSubmit(_Message):
    type: Literal["answer.submit"]
    data: AnswerData


class FeedbackData(_Strict):
    question: Position
    understood: StrictBool


class FeedbackSubmit(_Message):
    type: Literal["feedback.submit"]
    data: FeedbackData


class AvatarData(_Strict):
    avatar: Avatar


class AvatarChoose(_Message):
    type: Literal["avatar.choose"]
    data: AvatarData


class ReactionData(_Strict):
    reaction: Reaction


class ReactionSend(_Message):
    type: Literal["reaction.send"]
    data: ReactionData


class CommandData(_Strict):
    state_version: Version


class Command(_Message):
    type: Literal["game.start", "question.close", "game.next", "game.end"]
    data: CommandData


class LockData(_Strict):
    locked: StrictBool


class EntryLock(_Message):
    type: Literal["entry.lock"]
    data: LockData


class RemoveData(_Strict):
    player: Annotated[StrictInt, Field(ge=1)]


class PlayerRemove(_Message):
    type: Literal["player.remove"]
    data: RemoveData


type PlayerMessage = (
    Ping | StateRequest | AnswerSubmit | FeedbackSubmit | AvatarChoose | ReactionSend
)
type HostMessage = Ping | StateRequest | Command | EntryLock | PlayerRemove

player_messages: TypeAdapter[PlayerMessage] = TypeAdapter(
    Annotated[
        Ping | StateRequest | AnswerSubmit | FeedbackSubmit | AvatarChoose | ReactionSend,
        Field(discriminator="type"),
    ]
)
host_messages: TypeAdapter[HostMessage] = TypeAdapter(
    Annotated[Ping | StateRequest | Command | EntryLock | PlayerRemove, Field(discriminator="type")]
)

ERRORS = {
    "invalid_message": "Ce message n'est pas valable.",
    "invalid_transition": "Cette action n'est pas possible maintenant.",
    "stale_state": "L'écran n'était pas à jour. Vérifiez, puis réessayez.",
    "answer_too_early": "La question n'a pas encore commencé.",
    "answer_too_late": "Trop tard, la question est fermée.",
    "already_answered": "Tu as déjà répondu à cette question.",
    "not_eligible": "Tu joueras à partir de la prochaine question.",
    "rate_limited": "Trop de messages. Attends un instant.",
}
