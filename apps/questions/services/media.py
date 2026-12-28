import hashlib
import io
import uuid
import warnings

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from PIL import Image, ImageOps

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.questions.domain.media_type import detect_audio
from apps.questions.models import MediaFile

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
    )
    if same := MediaFile.objects.filter(content_hash=media.content_hash).first():
        raise BusinessError(f"Ce fichier est déjà dans la médiathèque : « {same.name} ».")
    if MediaFile.objects.filter(name__iexact=name).exists():
        raise BusinessError("Un autre fichier porte déjà ce nom.")

    media.file.save(f"{uuid.uuid4().hex}.{extension}", ContentFile(content), save=False)
    try:
        with transaction.atomic():
            media.save()
    except IntegrityError:
        media.file.delete(save=False)
        raise BusinessError("Ce fichier vient d'être ajouté par une autre personne.") from None
    return media


def free_name(name: str) -> str:
    """Phones give the same names again and again, so add a number when a name is taken."""
    stem, dot, extension = name.rpartition(".")
    candidate, number = name, 1
    while MediaFile.objects.filter(name__iexact=candidate).exists():
        number += 1
        candidate = f"{stem} {number}{dot}{extension}" if dot else f"{name} {number}"
    return candidate


@transaction.atomic
def delete_media(media: MediaFile) -> None:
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
    return data, extension
