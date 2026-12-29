"""Obvious dummy data for the tests."""

import io
from collections.abc import Sequence
from typing import Any

import av
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.accounts.models import User
from apps.core.csv_files import write_rows
from apps.games import presence
from apps.games.domain.modes import Mode
from apps.games.models import Game, Player
from apps.games.services.hosting import create_game
from apps.games.services.playing import join_game
from apps.questions.domain import csv_file
from apps.questions.domain.drafts import Kind, QuestionDraft
from apps.questions.models import Collection, MediaFile, Question, Source, Status, Topic
from apps.questions.services.media import add_media
from apps.questions.services.questions import save_question
from apps.quizzes.models import Quiz
from apps.quizzes.services import add_questions, create_quiz


def make_sound(container: str = "mp3", codec: str = "libmp3lame", **metadata: str) -> bytes:
    """A tenth of a second of silence, in a real file."""
    output = io.BytesIO()
    with av.open(output, mode="w", format=container) as target:
        target.metadata.update(metadata)
        stream: Any = target.add_stream(codec, rate=48000, layout="mono")
        frame = av.AudioFrame(format="s16", layout="mono", samples=4800)
        frame.sample_rate = 48000
        frame.planes[0].update(bytes(frame.planes[0].buffer_size))
        resampler = av.AudioResampler(
            format=stream.codec_context.format.name,
            layout="mono",
            rate=48000,
            frame_size=stream.codec_context.frame_size,
        )
        for part in [*resampler.resample(frame), *resampler.resample(None)]:
            target.mux(stream.encode(part))
        target.mux(stream.encode(None))
    return output.getvalue()


MP3 = make_sound()


def create_references() -> None:
    """Transactional tests empty the tables, including the rows created by migrations."""
    Topic.objects.get_or_create(name="Articles")
    Source.objects.get_or_create(
        name="Création originale",
        is_original=True,
        defaults={"default_licence": "Licence test", "default_attribution": "Auteur test"},
    )


def make_draft(**changes: Any) -> QuestionDraft:
    values: dict[str, Any] = {
        "kind": Kind.QCM,
        "statement": "Question test 1",
        "choices": ("Choix A", "Choix B"),
        "correct_choice": 2,
    }
    return QuestionDraft(**(values | changes))


def make_question(
    editor: User,
    *,
    status: Status = Status.TO_CHECK,
    private: bool = False,
    pictures: Sequence[MediaFile] = (),
    level: str = "A1",
    topic: Topic | None = None,
    **changes: Any,
) -> Question:
    source = Source.objects.get()
    question = Question(
        level=level,
        topic=topic or Topic.objects.get(name="Articles"),
        source=source,
        licence=source.default_licence,
        attribution=source.default_attribution,
        status=status,
    )
    save_question(question, make_draft(**changes), pictures=pictures, editor=editor)
    if not private:
        question.collection, question.owner = Collection.OFFICIAL, None
        question.save()
    return question


def make_row(**changes: str) -> dict[str, str]:
    return {
        "type": "qcm",
        "niveau": "A1",
        "theme": "Articles",
        "enonce": "Question test 1",
        "choix_1": "Choix A",
        "choix_2": "Choix B",
        "reponse": "2",
        "source": "Création originale",
        "licence": "Licence test",
        "attribution": "Auteur test",
    } | changes


def make_csv(*rows: dict[str, str]) -> bytes:
    return write_rows(csv_file.COLUMNS, rows).encode()


def make_upload(name: str, content: bytes) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, content)


def make_image(
    image_format: str = "PNG", size: tuple[int, int] = (40, 30), **options: Any
) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", size, "navy").save(output, format=image_format, **options)
    return output.getvalue()


def picture_question(user: User) -> dict[str, Any]:
    """A `qcm_image` question whose second picture is right. Its names must stay secret."""
    pictures = [
        add_file(user, "image", make_image(size=(40, 30 + n)), name=f"Secret {n}.png")
        for n in range(1, 5)
    ]
    return {
        "kind": Kind.QCM_IMAGE,
        "choices": tuple(picture.label for picture in pictures),
        "correct_choice": 2,
        "pictures": pictures,
    }


def make_quiz(owner: User, *questions: Question) -> Quiz:
    quiz = create_quiz(title="Quiz test", owner=owner)
    for question in questions:
        add_questions(quiz, [question.pk])
    return quiz


def _numbered(draft: dict[str, Any], number: int) -> dict[str, Any]:
    return {"statement": f"Question {number}"} | draft


def make_game(teacher: User, *drafts: dict[str, Any], team_count: int = 0) -> Game:
    """Create a game with one question per draft, or with one default question."""
    mode = Mode.EQUIPES if team_count else Mode.CLASSIQUE
    questions = [
        make_question(teacher, status=Status.PUBLISHED, **_numbered(draft, n))
        for n, draft in enumerate(drafts or ({},), start=1)
    ]
    return create_game(
        make_quiz(teacher, *questions), teacher=teacher, mode=mode, team_count=team_count
    )


def add_player(game: Game, nickname: str, *, connected: bool = True) -> tuple[Player, str]:
    token = join_game(game, nickname)
    player = Player.objects.get(game=game, nickname=nickname)
    if connected:
        presence.mark_connected(game.pk, player.pk, "test")
    return player, token


def add_file(user: User, kind: str, content: bytes, *, name: str = "fichier-test") -> MediaFile:
    return add_media(
        make_upload(name, content),
        kind=MediaFile.Kind(kind),
        name=name,
        alternative_text="Image test" if kind == "image" else "",
        user=user,
    )
