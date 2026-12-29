import re

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from apps.questions.domain import drafts
from apps.questions.domain.drafts import Kind, QuestionDraft

_EXTENSION = re.compile(r"(?<=.)\.(jpe?g|png|webp|mp3|ogg|m4a)$", re.IGNORECASE)

MAX_LICENCE = 120
MAX_ATTRIBUTION = 300
MAX_URL = 500
MAX_EXTERNAL_ID = 64


class QuestionType(models.TextChoices):
    QCM = Kind.QCM.value, "Choix multiple"
    QCM_IMAGE = Kind.QCM_IMAGE.value, "Choix d'images"
    TEXTE = Kind.TEXTE.value, "Réponse écrite"
    ORDRE = Kind.ORDRE.value, "Mots à ordonner"


class Level(models.TextChoices):
    A1 = "A1", "A1"
    A2 = "A2", "A2"
    B1 = "B1", "B1"
    B2 = "B2", "B2"
    C1 = "C1", "C1"


class Status(models.TextChoices):
    TO_CHECK = "to_check", "À vérifier"
    PUBLISHED = "published", "Publiée"
    ARCHIVED = "archived", "Archivée"


class Collection(models.TextChoices):
    """Who a question belongs to, and so who may change it."""

    # Changed by administrators only.
    OFFICIAL = "official", "Officielle"
    # Private to the teacher who wrote it.
    TEACHER = "teacher", "Enseignant"
    # What a teacher saw when adding a community question to a quiz. It never changes again.
    COMMUNITY = "community", "Communauté"


class Topic(models.Model):
    name = models.CharField("nom", max_length=60)
    image = models.ForeignKey(
        "MediaFile",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name="illustration",
        related_name="topics",
        limit_choices_to={"kind": "image"},
        help_text="Affichée avec les questions qui n'ont pas d'image.",
    )
    is_active = models.BooleanField(
        "actif",
        default=True,
        help_text="Un thème inactif n'est plus proposé pour les nouvelles questions.",
    )

    class Meta:
        verbose_name = "thème"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="topic_unique_name",
                violation_error_message="Ce thème existe déjà.",
            )
        ]

    def __str__(self) -> str:
        return self.name


class Source(models.Model):
    name = models.CharField("nom", max_length=120)
    is_original = models.BooleanField(
        "contenu original du site",
        default=False,
        help_text="Cochez seulement si les questions sont créées pour ce site. "
        "Sinon, une adresse web est demandée pour chaque question.",
    )
    default_licence = models.CharField("licence habituelle", max_length=MAX_LICENCE)
    default_attribution = models.CharField(
        "attribution habituelle",
        max_length=MAX_ATTRIBUTION,
        help_text="Le texte affiché pour citer l'auteur.",
    )
    url = models.URLField("site web", max_length=MAX_URL, blank=True)

    class Meta:
        verbose_name = "source"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="source_unique_name",
                violation_error_message="Cette source existe déjà.",
            )
        ]

    def __str__(self) -> str:
        return self.name


class MediaFile(models.Model):
    class Kind(models.TextChoices):
        IMAGE = "image", "Image"
        AUDIO = "audio", "Audio"

    kind = models.CharField(max_length=5, choices=Kind)
    file = models.FileField(max_length=100)
    name = models.CharField("nom du fichier", max_length=120)
    alternative_text = models.CharField(
        "description de l'image",
        max_length=250,
        blank=True,
        help_text="Pour les élèves qui ne voient pas l'image. Ne donnez pas la réponse.",
    )
    # Shown on the page of sources and licences.
    author = models.CharField("auteur", max_length=120, blank=True)
    licence = models.CharField("licence", max_length=MAX_LICENCE, blank=True)
    source_url = models.URLField("page d'origine", max_length=MAX_URL, blank=True)
    size = models.PositiveIntegerField()
    content_hash = models.CharField(max_length=64)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    # In the library of the site, for everybody. Otherwise only its owner can choose it.
    is_shared = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "fichier"
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"), "uploaded_by", name="media_unique_name", nulls_distinct=False
            ),
            models.UniqueConstraint(
                fields=["content_hash", "uploaded_by"],
                name="media_once_per_person",
                nulls_distinct=False,
            ),
            models.CheckConstraint(
                condition=Q(kind="audio") | ~Q(alternative_text=""),
                name="media_image_has_alternative_text",
            ),
            models.CheckConstraint(
                condition=Q(source_url="") | (~Q(author="") & ~Q(licence="")),
                name="media_from_elsewhere_is_credited",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def label(self) -> str:
        """The name as a reader expects it, without the extension of the file."""
        return _EXTENSION.sub("", self.name)


class Question(models.Model):
    # No default: forgetting to say who owns a question must fail.
    collection = models.CharField("espace", max_length=9, choices=Collection)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        related_name="questions",
        verbose_name="enseignant",
    )
    external_id = models.CharField(max_length=MAX_EXTERNAL_ID, blank=True)
    type = models.CharField("type", max_length=9, choices=QuestionType)
    level = models.CharField("niveau", max_length=2, choices=Level)
    topic = models.ForeignKey(Topic, on_delete=models.PROTECT, verbose_name="thème")
    statement = models.CharField("énoncé", max_length=drafts.MAX_STATEMENT)
    strict_accents = models.BooleanField(
        "accents obligatoires",
        default=False,
        help_text="Cochez si l'accent change le mot, par exemple « ou » et « où ».",
    )
    explanation = models.CharField(
        "explication",
        max_length=drafts.MAX_EXPLANATION,
        blank=True,
        help_text="Affichée après la réponse.",
    )
    time_limit = models.PositiveSmallIntegerField(
        "durée (secondes)",
        default=drafts.DEFAULT_TIME,
        validators=[MinValueValidator(drafts.MIN_TIME), MaxValueValidator(drafts.MAX_TIME)],
    )
    image = models.ForeignKey(
        MediaFile,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name="image",
        related_name="image_questions",
        limit_choices_to={"kind": MediaFile.Kind.IMAGE},
    )
    audio = models.ForeignKey(
        MediaFile,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name="audio",
        related_name="audio_questions",
        limit_choices_to={"kind": MediaFile.Kind.AUDIO},
    )
    source = models.ForeignKey(Source, on_delete=models.PROTECT, verbose_name="source")
    licence = models.CharField("licence", max_length=MAX_LICENCE, blank=True)
    attribution = models.CharField("attribution", max_length=MAX_ATTRIBUTION, blank=True)
    source_url = models.URLField("adresse web du contenu", max_length=MAX_URL, blank=True)
    modified = models.BooleanField(
        "contenu modifié par rapport à la source",
        default=False,
    )
    status = models.CharField("statut", max_length=9, choices=Status, default=Status.TO_CHECK)
    fingerprint = models.CharField(max_length=64, db_index=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_editor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        verbose_name = "question"
        ordering = ["-pk"]
        indexes = [models.Index(fields=["status", "level", "topic"], name="question_bank_filters")]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "source", "external_id"],
                condition=~Q(external_id=""),
                name="question_unique_external_id",
                nulls_distinct=False,
            ),
            models.CheckConstraint(
                condition=Q(collection="official", owner=None)
                | Q(collection__in=["teacher", "community"], owner__isnull=False),
                name="question_official_or_owned",
            ),
            models.CheckConstraint(
                condition=Q(time_limit__range=(drafts.MIN_TIME, drafts.MAX_TIME)),
                name="question_time_limit_range",
            ),
            models.CheckConstraint(
                condition=~Q(status="published") | (~Q(licence="") & ~Q(attribution="")),
                name="question_published_has_licence",
            ),
            models.CheckConstraint(
                condition=Q(type__in=QuestionType.values)
                & Q(level__in=Level.values)
                & Q(status__in=Status.values),
                name="question_valid_values",
            ),
        ]

    def __str__(self) -> str:
        return self.statement

    @property
    def is_official(self) -> bool:
        return self.collection == Collection.OFFICIAL

    @property
    def status_label(self) -> str:
        """A private question is never public, so the word « Publiée » would worry its author."""
        if self.status == Status.PUBLISHED and not self.is_official:
            return "Prête à jouer"
        return Status(self.status).label

    @property
    def visual(self) -> MediaFile | None:
        """The image above the answers. A `qcm_image` question has its own four."""
        if self.type == QuestionType.QCM_IMAGE:
            return None
        return self.image or self.topic.image

    @property
    def pictures(self) -> list[MediaFile]:
        """The choices of a `qcm_image` question."""
        return [choice.image for choice in self.choices.all() if choice.image]

    def to_draft(self) -> QuestionDraft:
        choices = list(self.choices.all())
        correct = next((choice.position for choice in choices if choice.is_correct), None)
        return QuestionDraft(
            kind=Kind(self.type),
            statement=self.statement,
            choices=tuple(choice.text for choice in choices),
            correct_choice=correct,
            answers=tuple(answer.text for answer in self.accepted_answers.all()),
            strict_accents=self.strict_accents,
            explanation=self.explanation,
            time_limit=self.time_limit,
        )


class Choice(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="choices")
    position = models.PositiveSmallIntegerField()
    # For a picture, its label: shown as the answer, but only after the closing.
    text = models.CharField(max_length=drafts.MAX_ANSWER)
    image = models.ForeignKey(
        MediaFile,
        on_delete=models.PROTECT,
        null=True,
        related_name="choices",
        limit_choices_to={"kind": MediaFile.Kind.IMAGE},
    )
    is_correct = models.BooleanField(default=False)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["question", "position"], name="choice_unique_position"),
            models.UniqueConstraint(
                fields=["question"], condition=Q(is_correct=True), name="choice_one_correct"
            ),
            models.CheckConstraint(
                condition=Q(position__range=(1, drafts.MAX_CHOICES)), name="choice_position_range"
            ),
        ]

    def __str__(self) -> str:
        return self.text


class AcceptedAnswer(models.Model):
    """An accepted answer for `texte`, or one word of the sentence for `ordre`."""

    question = models.ForeignKey(
        Question, on_delete=models.CASCADE, related_name="accepted_answers"
    )
    position = models.PositiveSmallIntegerField()
    text = models.CharField(max_length=drafts.MAX_ANSWER)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["question", "position"], name="answer_unique_position")
        ]

    def __str__(self) -> str:
        return self.text


class ErrorReport(models.Model):
    """A mistake reported by a reader. Never linked to a student."""

    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="error_reports")
    comment = models.CharField(
        "Quel est le problème ?",
        max_length=500,
        blank=True,
        help_text="Facultatif. N'écrivez pas votre nom.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        verbose_name = "erreur signalée"
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["created_at"], condition=Q(closed_at=None), name="error_report_open"
            )
        ]

    def __str__(self) -> str:
        return self.comment or "Sans commentaire"


class ImportJob(models.Model):
    class Status(models.TextChoices):
        PREVIEW = "preview", "Aperçu"
        DONE = "done", "Terminé"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="import_jobs"
    )
    file_name = models.CharField(max_length=120)
    status = models.CharField(max_length=7, choices=Status, default=Status.PREVIEW)
    # The file text, erased once the import is confirmed.
    content = models.TextField(blank=True)
    rejected_rows = models.JSONField(default=list)
    imported_count = models.PositiveIntegerField(default=0)
    published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.file_name
