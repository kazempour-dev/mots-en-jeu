"""The visuals that come with the site, kept in `content/pictures`.

OpenMoji drawings, photos in the public domain and one illustration for each topic. The SVG
files skip `add_media`, which refuses them from people: a test checks that they are harmless.
"""

import hashlib
import uuid
from csv import DictReader
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction

from apps.questions.models import MediaFile, Topic

FOLDER: Path = settings.BASE_DIR / "content" / "pictures"
CATALOGUE = FOLDER / "pictures.csv"


@dataclass(frozen=True)
class Picture:
    file: str
    name: str
    description: str
    # The topic that it illustrates, if any.
    topic: str
    author: str
    licence: str
    source_url: str

    @property
    def path(self) -> Path:
        return FOLDER / self.file

    @property
    def facts(self) -> dict[str, str]:
        """What may be corrected later in the catalogue."""
        return {
            "alternative_text": self.description,
            "author": self.author,
            "licence": self.licence,
            "source_url": self.source_url,
        }


def read_catalogue() -> list[Picture]:
    with CATALOGUE.open(encoding="utf-8", newline="") as file:
        return [
            Picture(
                file=row["fichier"],
                name=row["nom"],
                description=row["description"],
                topic=row["theme"],
                author=row["auteur"],
                licence=row["licence"],
                source_url=row["source"],
            )
            for row in DictReader(file)
        ]


@transaction.atomic
def load_pictures() -> int:
    """Add the missing pictures to the media library. Return how many were added."""
    library = MediaFile.objects.filter(is_shared=True)
    known = {media.name.lower(): media for media in library}
    hashes = set(library.values_list("content_hash", flat=True))
    added = 0
    for picture in read_catalogue():
        media = known.get(picture.name.lower())
        if media is None:
            content = picture.path.read_bytes()
            content_hash = hashlib.sha256(content).hexdigest()
            if content_hash in hashes:
                continue
            media = _create(picture, content, content_hash)
            added += 1
        elif media.uploaded_by_id is None:
            MediaFile.objects.filter(pk=media.pk).update(**picture.facts)
        if picture.topic:
            # A teacher may have chosen another illustration.
            Topic.objects.filter(name=picture.topic, image=None).update(image=media)
    return added


def _create(picture: Picture, content: bytes, content_hash: str) -> MediaFile:
    media = MediaFile(
        kind=MediaFile.Kind.IMAGE,
        name=picture.name,
        size=len(content),
        content_hash=content_hash,
        is_shared=True,
        **picture.facts,
    )
    # The address must not say what the picture shows: students can read it.
    name = f"{uuid.uuid4().hex}{picture.path.suffix}"
    media.file.save(name, ContentFile(content), save=False)
    media.save()
    return media
