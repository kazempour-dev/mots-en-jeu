from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import timedelta
from difflib import get_close_matches

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import connection, transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.questions.domain import csv_file
from apps.questions.domain.csv_example import EXAMPLES
from apps.questions.domain.csv_file import CsvFileError, CsvRow
from apps.questions.domain.csv_question import ParsedQuestion, parse_question
from apps.questions.domain.drafts import Kind, clean_text
from apps.questions.domain.problems import RowProblem
from apps.questions.models import (
    MAX_ATTRIBUTION,
    MAX_EXTERNAL_ID,
    MAX_LICENCE,
    MAX_URL,
    AcceptedAnswer,
    Choice,
    ImportJob,
    MediaFile,
    Question,
    Source,
    Status,
    Topic,
)
from apps.questions.selectors import editable_questions, official_questions, visible_media
from apps.questions.services.questions import (
    apply_draft,
    build_answers,
    build_choices,
    give_owner,
)

PREVIEW_LIFETIME = timedelta(hours=24)
# Any fixed number: imports wait for each other so that both cannot add the same question.
IMPORT_LOCK = 7_300_001
SAME_AS_BANK = "identique à une question déjà enregistrée"
KNOWN_EXTERNAL_ID = "id_externe déjà utilisé pour cette source"

_EXAMPLE_FINGERPRINTS = {
    parsed.draft.fingerprint for parsed, _ in map(parse_question, EXAMPLES) if parsed
}
_is_web_address = URLValidator(schemes=["http", "https"])


@dataclass(frozen=True)
class ValidRow:
    number: int
    parsed: ParsedQuestion
    topic: Topic
    source: Source
    image: MediaFile | None
    audio: MediaFile | None
    pictures: tuple[MediaFile, ...]


@dataclass(frozen=True)
class RejectedRow:
    row: CsvRow
    reasons: list[RowProblem]


@dataclass
class ImportAnalysis:
    valid: list[ValidRow] = field(default_factory=list)
    errors: list[RejectedRow] = field(default_factory=list)
    duplicates: list[RejectedRow] = field(default_factory=list)
    # Rows of the template that the teacher left in the file.
    example_count: int = 0

    @property
    def rejected(self) -> list[RejectedRow]:
        return sorted(self.errors + self.duplicates, key=lambda item: item.row.number)


def start_import(*, file_name: str, data: bytes, user: User) -> ImportJob:
    """Keep the file for the preview. No question is saved here."""
    _forget_old_previews()
    try:
        content = csv_file.decode(data)
        csv_file.read_rows(content)
    except CsvFileError as error:
        raise BusinessError(str(error)) from None
    return ImportJob.objects.create(user=user, file_name=file_name[:120], content=content)


def analyse(content: str, user: User) -> ImportAnalysis:
    references = _References(user)
    analysis = ImportAnalysis()
    for row in csv_file.read_rows(content):
        parsed, errors = parse_question(row.values)
        errors = [*row.errors, *errors]
        if parsed is None:
            # Every problem of the row at once, so that one correction is enough.
            errors += references.check_names(row.values)
        if parsed and parsed.draft.fingerprint in _EXAMPLE_FINGERPRINTS:
            analysis.example_count += 1
            continue
        valid = references.resolve(row.number, parsed, errors) if parsed else None
        if errors or valid is None:
            analysis.errors.append(RejectedRow(row, errors))
        elif reason := references.find_duplicate(valid):
            analysis.duplicates.append(RejectedRow(row, [reason]))
        else:
            analysis.valid.append(valid)
    return analysis


@transaction.atomic
def confirm_import(job_id: int, *, user: User, publish: bool) -> ImportJob:
    """Import the valid rows: private questions, or official ones for an administrator."""
    job = ImportJob.objects.select_for_update().get(pk=job_id, user=user)
    if job.status == ImportJob.Status.DONE:
        return job
    if is_expired(job):
        raise BusinessError("Cet aperçu a expiré. Envoyez le fichier à nouveau.")

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [IMPORT_LOCK])
    analysis = analyse(job.content, user)
    _create_questions(
        analysis.valid, status=Status.PUBLISHED if publish else Status.TO_CHECK, user=user
    )

    job.status = ImportJob.Status.DONE
    job.content = ""
    job.rejected_rows = [_describe(rejected) for rejected in analysis.rejected]
    job.imported_count = len(analysis.valid)
    job.published = publish
    job.confirmed_at = timezone.now()
    job.save()
    return job


def is_expired(job: ImportJob) -> bool:
    is_preview = job.status == ImportJob.Status.PREVIEW
    return is_preview and job.created_at < timezone.now() - PREVIEW_LIFETIME


def erase_expired_previews() -> None:
    """Forget the files that nobody confirmed. Their page still says that they expired."""
    limit = timezone.now() - PREVIEW_LIFETIME
    expired = ImportJob.objects.filter(status=ImportJob.Status.PREVIEW, created_at__lt=limit)
    expired.exclude(content="").update(content="")


def rejected_rows(job: ImportJob) -> list[dict[str, str]]:
    """Rejected rows with their reason, before or after the confirmation."""
    if job.status == ImportJob.Status.DONE:
        rows: list[dict[str, str]] = job.rejected_rows
        return rows
    return [_describe(rejected) for rejected in analyse(job.content, job.user).rejected]


def _describe(rejected: RejectedRow) -> dict[str, str]:
    values = {name: rejected.row.values.get(name, "") for name in csv_file.COLUMNS}
    return values | {
        "ligne": str(rejected.row.number),
        "motif": " / ".join(map(str, rejected.reasons)),
    }


def _forget_old_previews() -> None:
    ImportJob.objects.filter(
        status=ImportJob.Status.PREVIEW, created_at__lt=timezone.now() - PREVIEW_LIFETIME
    ).delete()


def _create_questions(rows: list[ValidRow], *, status: Status, user: User) -> None:
    questions = [_build_question(row, status, user) for row in rows]
    Question.objects.bulk_create(questions)
    choices: list[Choice] = []
    answers: list[AcceptedAnswer] = []
    for question, row in zip(questions, rows, strict=True):
        choices += build_choices(question, row.parsed.draft, row.pictures)
        answers += build_answers(question, row.parsed.draft)
    Choice.objects.bulk_create(choices)
    AcceptedAnswer.objects.bulk_create(answers)


def _build_question(row: ValidRow, status: Status, user: User) -> Question:
    parsed = row.parsed
    question = Question(
        external_id=parsed.external_id,
        level=parsed.level,
        topic=row.topic,
        image=row.image,
        audio=row.audio,
        source=row.source,
        source_url=parsed.source_url,
        licence=parsed.licence,
        attribution=parsed.attribution,
        modified=parsed.modified,
        status=status,
        last_editor=user,
    )
    give_owner(question, user)
    apply_draft(question, parsed.draft)
    return question


class _References:
    """Everything already in the database, loaded once for the whole file."""

    def __init__(self, user: User) -> None:
        self.topics = {topic.name.lower(): topic for topic in Topic.objects.filter(is_active=True)}
        self.sources = {source.name.lower(): source for source in Source.objects.all()}
        self.media = {(media.kind, media.name.lower()): media for media in visible_media(user)}
        # A teacher must not learn what the colleagues wrote, so only their own space counts.
        questions = official_questions() if user.is_admin else editable_questions(user)
        self.fingerprints = dict.fromkeys(
            questions.values_list("fingerprint", flat=True), SAME_AS_BANK
        )
        self.external_ids = dict.fromkeys(
            questions.exclude(external_id="").values_list("source_id", "external_id"),
            KNOWN_EXTERNAL_ID,
        )

    def resolve(
        self, number: int, parsed: ParsedQuestion, errors: list[RowProblem]
    ) -> ValidRow | None:
        """Find the objects that the row names, or add the reasons to `errors`."""
        topic = self._find_topic(parsed.topic, errors)
        source = self._find_source(parsed.source, errors)
        if source:
            errors += _check_source_url(source, parsed.source_url)
        errors += _check_lengths(parsed)
        image = self._find_media(MediaFile.Kind.IMAGE, parsed.image, errors)
        audio = self._find_media(MediaFile.Kind.AUDIO, parsed.audio, errors)
        pictures = self._find_pictures(parsed, errors)
        if errors or topic is None or source is None:
            return None
        return ValidRow(number, parsed, topic, source, image, audio, pictures)

    def check_names(self, values: Mapping[str, str]) -> list[RowProblem]:
        """Look up the names of a row that cannot be read as a question."""
        errors: list[RowProblem] = []
        names = {name: clean_text(value) for name, value in values.items()}
        if topic := names.get("theme"):
            self._find_topic(topic, errors)
        if source := names.get("source"):
            self._find_source(source, errors)
        self._find_media(MediaFile.Kind.IMAGE, names.get("image", ""), errors)
        self._find_media(MediaFile.Kind.AUDIO, names.get("audio", ""), errors)
        return errors

    def _find_topic(self, name: str, errors: list[RowProblem]) -> Topic | None:
        topic = self.topics.get(name.lower())
        if topic is None:
            names = [topic.name for topic in self.topics.values()]
            errors.append(_unknown("theme", name, "n'est pas un thème du site.", names))
        return topic

    def _find_source(self, name: str, errors: list[RowProblem]) -> Source | None:
        source = self.sources.get(name.lower())
        if source is None:
            names = [source.name for source in self.sources.values()]
            errors.append(_unknown("source", name, "n'est pas une source du site.", names))
        return source

    def find_duplicate(self, row: ValidRow) -> RowProblem | None:
        """Return why the row is a duplicate. Otherwise remember it for the next rows."""
        fingerprint = row.parsed.draft.fingerprint
        external_key = (row.source.pk, row.parsed.external_id)
        reason = self.fingerprints.get(fingerprint) or self.external_ids.get(external_key)
        if reason:
            return RowProblem("", f"Doublon : {reason}.", "Effacez cette ligne ou changez-la.")
        self.fingerprints[fingerprint] = f"identique à la ligne {row.number}"
        if row.parsed.external_id:
            self.external_ids[external_key] = f"même id_externe que la ligne {row.number}"
        return None

    def _find_pictures(
        self, parsed: ParsedQuestion, errors: list[RowProblem]
    ) -> tuple[MediaFile, ...]:
        if parsed.draft.kind is not Kind.QCM_IMAGE:
            return ()
        image = MediaFile.Kind.IMAGE
        found = [self._find_media(image, name, errors) for name in parsed.draft.choices]
        return tuple(picture for picture in found if picture)

    def _find_media(self, kind: str, name: str, errors: list[RowProblem]) -> MediaFile | None:
        if not name:
            return None
        media = self.media.get((kind, name.lower()))
        if media is None:
            names = [media.name for media in self.media.values() if media.kind == kind]
            errors.append(_unknown(kind, name, "n'est pas dans la médiathèque.", names))
        return media


def check_source_url(source: Source, url: str) -> str | None:
    """Return the problem with the address of a question's content, if any."""
    if source.is_original:
        return "à laisser vide pour un contenu original." if url else None
    if not url:
        return "obligatoire pour une source externe."
    try:
        _is_web_address(url)
    except ValidationError:
        return "cette adresse web n'est pas valable."
    return None


def _check_source_url(source: Source, url: str) -> list[RowProblem]:
    problem = check_source_url(source, url)
    if problem is None:
        return []
    fix = "Videz la case." if source.is_original else "Recopiez l'adresse, avec https://."
    return [RowProblem("url_source", problem, fix)]


def _unknown(column: str, value: str, problem: str, names: Iterable[str]) -> RowProblem:
    """Suggest the closest name: most mistakes are a missing letter or accent."""
    by_key = {name.lower(): name for name in names}
    closest = get_close_matches(value.lower(), by_key, n=1)
    fix = f"Voulez-vous dire « {by_key[closest[0]]} » ? " if closest else ""
    place = "la médiathèque" if column in MediaFile.Kind.values else "la page d'import"
    return RowProblem(
        column, f"« {value[:60]} » {problem}", f"{fix}Recopiez un nom affiché dans {place}."
    )


def _check_lengths(parsed: ParsedQuestion) -> list[RowProblem]:
    limits: list[tuple[str, str, int]] = [
        ("id_externe", parsed.external_id, MAX_EXTERNAL_ID),
        ("url_source", parsed.source_url, MAX_URL),
        ("licence", parsed.licence, MAX_LICENCE),
        ("attribution", parsed.attribution, MAX_ATTRIBUTION),
    ]
    return [
        RowProblem(name, f"le texte dépasse {limit} caractères.", "Raccourcissez-le.")
        for name, value, limit in limits
        if len(value) > limit
    ]
