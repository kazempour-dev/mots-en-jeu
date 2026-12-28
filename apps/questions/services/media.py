import hashlib
import io
import subprocess
import sys
import uuid
import warnings

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from PIL import Image, ImageOps

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.questions import audio_worker
from apps.questions.domain.media_type import detect_audio
from apps.questions.models import MediaFile
from apps.questions.selectors import deletable_media, visible_media

AUDIO_TIMEOUT = 25
MAX_IMAGE_BYTES = 2 * 1024 * 1024
MAX_AUDIO_BYTES = 5 * 1024 * 1024
# What the site keeps, so that a phone on a slow network can show a question at once.
MAX_STORED_BYTES = 60 * 1000
MAX_IMAGE_SIDE = 1280
MAX_IMAGE_PIXELS = 40_000_000
IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")


def add_media(
    upload: UploadedFile,
    *,
    kind: str,
    name: str,
    alternative_text: str,
    user: User,
    author: str = "",
    licence: str = "",
    source_url: str = "",
) -> MediaFile:
    is_image = kind == MediaFile.Kind.IMAGE
    limit = MAX_IMAGE_BYTES if is_image else MAX_AUDIO_BYTES
    if (upload.size or 0) > limit:
        raise BusinessError(f"Le fichier dépasse {limit // 1024 // 1024} Mo.")

    original = upload.read()
    content, extension = _prepare_image(original) if is_image else _prepare_audio(original)
    media = MediaFile(
        kind=kind,
        name=name,
        alternative_text=alternative_text if is_image else "",
        author=author,
        licence=licence,
        source_url=source_url,
        size=len(content),
        content_hash=hashlib.sha256(content).hexdigest(),
        uploaded_by=user,
        is_shared=user.is_admin,
    )
    if same := visible_media(user).filter(content_hash=media.content_hash).first():
        raise BusinessError(f"Ce fichier est déjà dans la médiathèque : « {same.name} ».")
    if visible_media(user).filter(name__iexact=name).exists():
        raise BusinessError("Un autre fichier porte déjà ce nom.")

    media.file.save(f"{uuid.uuid4().hex}.{extension}", ContentFile(content), save=False)
    try:
        with transaction.atomic():
            media.save()
    except IntegrityError:
        media.file.delete(save=False)
        raise BusinessError("Ce fichier vient d'être ajouté.") from None
    return media


def free_name(name: str, user: User) -> str:
    """Phones give the same names again and again, so add a number when a name is taken."""
    stem, dot, extension = name.rpartition(".")
    candidate, number = name, 1
    while visible_media(user).filter(name__iexact=candidate).exists():
        number += 1
        candidate = f"{stem} {number}{dot}{extension}" if dot else f"{name} {number}"
    return candidate


@transaction.atomic
def delete_media(media: MediaFile, *, user: User) -> None:
    if not deletable_media(user).filter(pk=media.pk).exists():
        raise BusinessError("Vous pouvez supprimer seulement vos propres fichiers.")
    uses = (media.image_questions, media.audio_questions, media.choices, media.topics)
    if any(use.exists() for use in uses):
        raise BusinessError("Ce fichier est utilisé par une question ou un thème.")
    file = media.file
    try:
        media.delete()
    except ProtectedError:
        raise BusinessError("Ce fichier a servi dans une partie. Il est conservé.") from None
    transaction.on_commit(lambda: file.delete(save=False))


def _prepare_image(data: bytes) -> tuple[bytes, str]:
    """Rebuild the image, which drops its metadata such as the place of a photo."""
    try:
        with (
            warnings.catch_warnings(),
            Image.open(io.BytesIO(data), formats=IMAGE_FORMATS) as image,
        ):
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise BusinessError("Cette image est trop grande.")
            return shrink_image(image), "webp"
    except (OSError, ValueError, SyntaxError, Warning, Image.DecompressionBombError):
        raise BusinessError("Ce fichier n'est pas une image JPEG, PNG ou WebP valable.") from None


def shrink_image(image: Image.Image) -> bytes:
    """Return a WebP file of at most `MAX_STORED_BYTES`, as sharp as this size allows."""
    has_transparency = image.has_transparency_data
    result = ImageOps.exif_transpose(image).convert("RGBA" if has_transparency else "RGB")
    result.info.clear()
    side = MAX_IMAGE_SIDE
    while True:
        result.thumbnail((side, side))
        for quality in (82, 70, 58):
            output = io.BytesIO()
            result.save(output, format="WEBP", quality=quality, method=6)
            if output.tell() <= MAX_STORED_BYTES:
                return output.getvalue()
        side = side * 4 // 5


def _prepare_audio(data: bytes) -> tuple[bytes, str]:
    extension = detect_audio(data)
    if extension is None:
        raise BusinessError("Ce fichier n'est pas un fichier audio MP3, OGG ou M4A.")
    try:
        # -I: the process imports nothing from the folder where it starts.
        result = subprocess.run(  # noqa: S603 - fixed program, and the file goes through a pipe
            [sys.executable, "-I", audio_worker.__file__, extension],
            input=data,
            capture_output=True,
            timeout=AUDIO_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise BusinessError("Ce fichier audio ne peut pas être lu.") from None
    if result.returncode == audio_worker.TOO_LONG:
        raise BusinessError(f"Le son dépasse {audio_worker.MAX_SECONDS // 60} minutes.")
    if result.returncode or not result.stdout:
        raise BusinessError("Ce fichier audio ne peut pas être lu.")
    return result.stdout, "mp3"
