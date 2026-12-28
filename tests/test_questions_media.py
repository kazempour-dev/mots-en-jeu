import io
from pathlib import Path
from typing import Any

import pytest
from django.test import Client
from PIL import Image
from pytest_django import Settings

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.questions.domain.media_type import detect_audio
from apps.questions.models import MediaFile, Question
from apps.questions.services import media as media_services
from apps.questions.services.media import shrink_image
from tests.factories import MP3, add_file, make_image, make_question, make_sound, make_upload

pytestmark = pytest.mark.django_db

URL = "/questions/medias/"


@pytest.fixture(autouse=True)
def _media_folder(settings: Settings, tmp_path: Path) -> None:
    settings.MEDIA_ROOT = tmp_path


def send(
    client: Client, name: str, content: bytes, *, kind: str = "image", text: str = "Test"
) -> str:
    data = {
        "kind": kind,
        "file": make_upload(name, content),
        "alternative_text": text,
        "licence": "Image personnelle" if kind == "image" else "",
    }
    return client.post(URL, data, follow=True).text


@pytest.mark.parametrize("image_format", ["PNG", "JPEG", "WEBP"])
def test_image_is_rebuilt_and_renamed(teacher_client: Client, image_format: str) -> None:
    exif = Image.Exif()
    exif[0x010E] = "LIEU SECRET"
    content = make_image(image_format, size=(2000, 1000), exif=exif)
    assert b"LIEU SECRET" in content
    assert "est ajouté" in send(teacher_client, "Ma photo.html", content)

    media = MediaFile.objects.get()
    assert media.name == "Ma photo.html"
    assert media.file.name.endswith(".webp")
    assert "photo" not in media.file.name
    assert b"LIEU SECRET" not in media.file.read()
    with Image.open(media.file.path) as saved:
        assert saved.size == (1280, 640)


def test_stored_image_is_light() -> None:
    # Noise is the worst case for compression.
    noise = Image.effect_noise((2000, 1500), 120)
    content = shrink_image(noise)
    assert len(content) <= 60_000
    with Image.open(io.BytesIO(content)) as saved:
        assert saved.width / saved.height == pytest.approx(4 / 3, abs=0.02)
    transparent = shrink_image(Image.new("RGBA", (10, 10), (0, 0, 0, 0)))
    with Image.open(io.BytesIO(transparent)) as saved:
        assert saved.mode == "RGBA"


@pytest.mark.parametrize(
    ("container", "codec"), [("mp3", "libmp3lame"), ("ogg", "libopus"), ("ipod", "aac")]
)
def test_sound_is_written_again_without_its_comments(
    teacher: User, container: str, codec: str
) -> None:
    sound = make_sound(container, codec, title="Salle 12 de Test")
    assert b"Salle 12 de Test" in sound
    media = add_file(teacher, "audio", sound)
    kept = media.file.read()
    assert media.file.name.endswith(".mp3")
    assert detect_audio(kept) == "mp3"
    assert b"Salle 12" not in kept


def test_sound_that_cannot_be_read_is_refused(teacher: User, monkeypatch: Any) -> None:
    for broken in (b"ID3" + b"x" * 5000, b"OggS" + b"\0" * 500, make_sound()[:60]):
        with pytest.raises(BusinessError, match="ne peut pas être lu"):
            add_file(teacher, "audio", broken)
    monkeypatch.setattr(media_services, "AUDIO_TIMEOUT", 0.001)
    with pytest.raises(BusinessError, match="ne peut pas être lu"):
        add_file(teacher, "audio", make_sound())
    assert not MediaFile.objects.exists()


def test_teachers_only_see_and_delete_their_own_files(
    teacher_client: Client, teacher: User, admin_user: User
) -> None:
    colleague = User.objects.create_user("c@example.test", "C")
    shared = add_file(admin_user, "image", make_image(), name="Commune")
    private = add_file(colleague, "image", make_image(size=(50, 50)), name="Privée")
    own = add_file(teacher, "image", make_image(size=(60, 60)), name="À moi")
    page = teacher_client.get("/questions/medias/").text
    assert "Commune" in page and "À moi" in page and "Privée" not in page
    codes = [
        teacher_client.post(f"/questions/medias/{file.pk}/supprimer/").status_code
        for file in (shared, private, own)
    ]
    assert codes == [404, 404, 302]
    # The same file as a colleague is accepted, and nothing says that it exists.
    add_file(teacher, "image", make_image(size=(50, 50)), name="Privée")


def test_audio_is_accepted_by_content(teacher_client: Client) -> None:
    assert "est ajouté" in send(teacher_client, "son.txt", MP3, kind="audio", text="")
    assert MediaFile.objects.get().file.name.endswith(".mp3")


@pytest.mark.parametrize(
    ("name", "content", "kind", "text", "message"),
    [
        ("a.png", b"<script>", "image", "Test", "pas une image"),
        ("a.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image", "Test", "pas une image"),
        ("a.gif", make_image("GIF"), "image", "Test", "pas une image"),
        ("a.png", make_image()[:60], "image", "Test", "pas une image"),
        ("a.png", make_image(), "image", "", "Décrivez l&#x27;image"),
        ("a.png", b"x" * (2 * 1024 * 1024 + 1), "image", "Test", "dépasse 2 Mo"),
        ("a.mp3", b"<html>", "audio", "", "pas un fichier audio"),
        ("a.mp3", b"ID3" + b"x" * (5 * 1024 * 1024), "audio", "", "dépasse 5 Mo"),
        ("x" * 101, make_image(), "image", "Test", "trop long"),
    ],
)
def test_refused_files(
    teacher_client: Client,
    tmp_path: Path,
    name: str,
    content: bytes,
    kind: str,
    text: str,
    message: str,
) -> None:
    assert message in send(teacher_client, name, content, kind=kind, text=text)
    assert not MediaFile.objects.exists()
    assert list(tmp_path.iterdir()) == []


def test_huge_dimensions_are_refused(teacher_client: Client) -> None:
    content = make_image(size=(8000, 5001))
    assert "trop grande" in send(teacher_client, "a.png", content)


def test_duplicates_are_refused(teacher_client: Client) -> None:
    send(teacher_client, "a.png", make_image())
    assert "déjà dans la médiathèque" in send(teacher_client, "b.png", make_image())
    other = make_image(size=(10, 10))
    assert "porte déjà ce nom" in send(teacher_client, "A.png", other)


def test_only_unused_files_can_be_deleted(
    teacher_client: Client, teacher: User, tmp_path: Path
) -> None:
    send(teacher_client, "a.png", make_image())
    media = MediaFile.objects.get()
    question = make_question(teacher, private=True)
    Question.objects.filter(pk=question.pk).update(image=media)
    assert media.file.url in teacher_client.get(f"/questions/{question.pk}/").text

    url = f"{URL}{media.pk}/supprimer/"
    assert "définitivement" in teacher_client.get(url).text
    assert "utilisé par une question" in teacher_client.post(url, follow=True).text
    Question.objects.update(image=None)
    teacher_client.post(url)
    assert not MediaFile.objects.exists()


UPLOAD = {
    "nouvelle-alternative_text": "Description test",
    "nouvelle-licence": "Image personnelle",
}


@pytest.fixture
def question_data(teacher: User) -> dict[str, str]:
    question = make_question(teacher, private=True)
    return {
        "level": "A1",
        "topic": str(question.topic_id),
        "statement": "Question test 2",
        "choice_1": "Choix A",
        "choice_2": "Choix B",
        "correct_choice": "1",
        "time_limit": "20",
        "source": str(question.source_id),
    }


def post_image(
    client: Client, data: dict[str, str], extra: dict[str, str] | None = None, *, size: int = 40
) -> str:
    question = Question.objects.get()
    image = make_upload("a.png", make_image(size=(size, 30)))
    sent = data | UPLOAD | {"nouvelle-file": image} | (extra or {})
    return client.post(f"/questions/{question.pk}/modifier/", sent, follow=True).text


def test_image_is_added_and_replaced_from_the_question(
    teacher_client: Client, question_data: dict[str, str]
) -> None:
    page = post_image(teacher_client, question_data, {"preview": ""})
    first = MediaFile.objects.get()
    # The preview shows it and keeps it chosen, but the question is not saved yet.
    assert page.count(first.file.url) == 2
    assert f'<option value="{first.pk}" selected' in page
    assert Question.objects.get().image is None

    teacher_client.post(
        f"/questions/{Question.objects.get().pk}/modifier/", question_data | {"image": first.pk}
    )
    assert Question.objects.get().image == first
    # Phones reuse the same names.
    post_image(teacher_client, question_data | {"image": str(first.pk)}, size=50)
    second = Question.objects.get().image
    assert second is not None
    assert (second.name, second.licence) == ("a 2.png", "Image personnelle")
    assert MediaFile.objects.count() == 2


def test_refused_image_does_not_save_the_question(
    teacher_client: Client, question_data: dict[str, str]
) -> None:
    page = post_image(teacher_client, question_data, {"nouvelle-licence": "CC0"})
    assert "Obligatoire si l&#x27;image n&#x27;est pas de vous." in page
    page = post_image(teacher_client, question_data, {"nouvelle-licence": ""})
    assert "Dites d&#x27;où vient l&#x27;image." in page
    question = Question.objects.get()
    bad = question_data | UPLOAD | {"nouvelle-file": make_upload("a.png", b"<script>")}
    assert "pas une image" in teacher_client.post(f"/questions/{question.pk}/modifier/", bad).text
    question.refresh_from_db()
    assert question.statement == "Question test 1"
    assert not MediaFile.objects.exists()


def test_photo_from_elsewhere_keeps_its_credit(
    admin_client: Client, question_data: dict[str, str]
) -> None:
    credit = {
        "nouvelle-licence": "CC0",
        "nouvelle-author": "Auteur test",
        "nouvelle-source_url": "https://example.test/photo",
    }
    Question.objects.update(collection="official", owner=None)
    post_image(admin_client, question_data, credit)
    page = admin_client.get("/sources-et-licences/").text
    assert "Auteur test" in page
    assert "https://example.test/photo" in page
