"""What members write. Contents, versions and votes never change: the database refuses it."""

import hashlib
import re
from typing import Any

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.community.domain import rules
from apps.questions.domain import drafts
from apps.questions.domain.drafts import Kind, QuestionDraft
from apps.questions.models import Level, MediaFile, QuestionType, Topic

RESOURCE = "ressource"
KINDS = [*QuestionType.choices, (RESOURCE, "Ressource")]
_NOT_LETTERS = re.compile(r"[\W_]+")


class Content(models.Model):
    """One state of a question or of a resource. A change always creates another one."""

    kind = models.CharField("type", max_length=9, choices=KINDS)
    level = models.CharField("niveau", max_length=2, choices=Level)
    topic = models.ForeignKey(Topic, on_delete=models.PROTECT, related_name="+")
    # The title of a resource.
    statement = models.CharField(max_length=drafts.MAX_STATEMENT)
    # Only for a resource.
    text = models.TextField(blank=True, max_length=rules.MAX_RESOURCE)
    link = models.CharField(max_length=rules.MAX_LINK, blank=True)
    # Only for a question. The same meaning as in `QuestionDraft`.
    choices = models.JSONField(default=list)
    correct_choice = models.PositiveSmallIntegerField(null=True)
    answers = models.JSONField(default=list)
    strict_accents = models.BooleanField(default=False)
    explanation = models.CharField(max_length=drafts.MAX_EXPLANATION, blank=True)
    time_limit = models.PositiveSmallIntegerField(default=drafts.DEFAULT_TIME)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=[value for value, _ in KINDS], level__in=Level.values),
                name="community_content_valid_values",
            ),
            models.CheckConstraint(
                condition=Q(kind=RESOURCE, correct_choice=None) & ~Q(text="")
                | ~Q(kind=RESOURCE) & Q(text="", link=""),
                name="community_content_question_or_resource",
            ),
            models.CheckConstraint(
                condition=Q(link="") | Q(link__startswith="https://"),
                name="community_content_link_is_https",
            ),
            models.CheckConstraint(
                condition=~Q(kind__in=["qcm", "qcm_image"]) | Q(correct_choice__range=(1, 4)),
                name="community_content_has_one_answer",
            ),
        ]

    def __str__(self) -> str:
        return self.statement

    @property
    def is_question(self) -> bool:
        return self.kind != RESOURCE

    @property
    def link_host(self) -> str:
        return rules.host_of(self.link)

    @property
    def image(self) -> MediaFile | None:
        """The picture above the answers, chosen by the author or given by the topic."""
        if self.kind in (RESOURCE, Kind.QCM_IMAGE):
            return None
        return self.chosen_image or self.topic.image

    @property
    def chosen_image(self) -> MediaFile | None:
        return next((item.media for item in self.pictures.all() if item.position == 0), None)

    @property
    def picture_choices(self) -> list[MediaFile]:
        return [item.media for item in self.pictures.all() if item.position > 0]

    def to_draft(self) -> QuestionDraft:
        return QuestionDraft(
            kind=Kind(self.kind),
            statement=self.statement,
            choices=tuple(self.choices),
            correct_choice=self.correct_choice,
            answers=tuple(self.answers),
            strict_accents=self.strict_accents,
            explanation=self.explanation,
            time_limit=self.time_limit,
        )

    @property
    def fingerprint(self) -> str:
        """Identical for two contents that differ only by capitals, spaces or punctuation."""
        answer = self.to_draft().readable_solution if self.is_question else self.text
        parts = [
            _NOT_LETTERS.sub(" ", part.casefold()).strip() for part in (self.statement, answer)
        ]
        kind = "ressource" if not self.is_question else self.kind
        return hashlib.sha256("|".join([kind, *parts]).encode()).hexdigest()

    def to_fields(self) -> dict[str, str]:
        """Every part as text, to compare two versions."""
        fields = {"Niveau": self.level, "Thème": self.topic.name}
        if not self.is_question:
            return fields | {"Titre": self.statement, "Texte": self.text, "Lien": self.link}
        draft = self.to_draft()
        fields["Énoncé"] = self.statement
        for number, choice in enumerate((text for text in self.choices if text), start=1):
            fields[f"Choix {number}"] = choice
        fields["Bonne réponse"] = draft.readable_solution
        if self.kind == Kind.TEXTE:
            fields["Accents obligatoires"] = "oui" if self.strict_accents else "non"
        fields["Image"] = self.chosen_image.label if self.chosen_image else ""
        fields["Explication"] = self.explanation
        fields["Durée"] = f"{self.time_limit} s"
        return fields


class ContentPicture(models.Model):
    """A picture of the site library. Position 0 is above the answers, 1 to 4 are choices."""

    content = models.ForeignKey(Content, on_delete=models.PROTECT, related_name="pictures")
    position = models.PositiveSmallIntegerField()
    media = models.ForeignKey(MediaFile, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["content", "position"], name="community_picture_position"
            ),
            models.CheckConstraint(
                condition=Q(position__range=(0, drafts.MAX_CHOICES)),
                name="community_picture_position_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.position}. {self.media}"


class HiddenBy(models.TextChoices):
    REPORTS = "reports", "Signalements graves"
    ADMIN = "admin", "Décision d'un administrateur"
    ACCOUNT = "account", "Tout le compte est masqué"


class Item(models.Model):
    """A question or a resource, whatever its version."""

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="community_items"
    )
    # Empty only while the first version is being written, in the same transaction.
    current = models.OneToOneField("Version", on_delete=models.PROTECT, null=True, related_name="+")
    fingerprint = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    hidden_at = models.DateTimeField(null=True)
    hidden_because = models.CharField(max_length=7, choices=HiddenBy, blank=True)

    class Meta:
        ordering = ["-pk"]
        constraints = [
            models.UniqueConstraint(fields=["fingerprint"], name="community_item_no_duplicate"),
            models.CheckConstraint(
                condition=Q(hidden_at=None, hidden_because="")
                | Q(hidden_at__isnull=False) & ~Q(hidden_because=""),
                name="community_item_hidden_with_reason",
            ),
        ]

    def __str__(self) -> str:
        return str(self.content)

    @property
    def content(self) -> Content:
        assert self.current is not None  # noqa: S101 - see the field
        return self.current.content


class Version(models.Model):
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveSmallIntegerField()
    content = models.ForeignKey(Content, on_delete=models.PROTECT, related_name="+")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=rules.MAX_REASON)
    # Who let it in, when it comes from a correction: the author, an administrator or the votes.
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    proposal = models.OneToOneField(
        "Proposal", on_delete=models.PROTECT, null=True, related_name="version"
    )
    restored_from = models.ForeignKey("self", on_delete=models.PROTECT, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(fields=["item", "number"], name="community_version_number"),
        ]

    def __str__(self) -> str:
        return f"Version {self.number}"


class Proposal(models.Model):
    """A correction by somebody who is not the author."""

    class Status(models.TextChoices):
        OPEN = "open", "En attente"
        APPLIED = "applied", "Appliquée"
        REFUSED = "refused", "Refusée"
        WITHDRAWN = "withdrawn", "Retirée"
        OUTDATED = "outdated", "Dépassée par une autre version"

    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="proposals")
    base = models.ForeignKey(Version, on_delete=models.PROTECT, related_name="+")
    content = models.ForeignKey(Content, on_delete=models.PROTECT, related_name="+")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=rules.MAX_REASON)
    status = models.CharField(max_length=9, choices=Status, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status="open", closed_at=None)
                | ~Q(status="open") & Q(closed_at__isnull=False),
                name="community_proposal_open_or_closed",
            ),
            models.UniqueConstraint(
                fields=["item", "author"],
                condition=Q(status="open"),
                name="community_proposal_one_open",
            ),
        ]

    def __str__(self) -> str:
        return self.reason


class Vote(models.Model):
    """Somebody agrees with a correction. A trigger refuses the vote of its own author."""

    proposal = models.ForeignKey(Proposal, on_delete=models.PROTECT, related_name="votes")
    voter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(fields=["proposal", "voter"], name="community_vote_once"),
        ]

    def __str__(self) -> str:
        return f"{self.voter_id} → {self.proposal_id}"


class Objection(models.TextChoices):
    WRONG_ANSWER = "answer", "La réponse est fausse"
    LANGUAGE = "language", "Erreur de langue"
    LEVEL = "level", "Niveau mal choisi"
    PICTURE = "picture", "Image qui ne convient pas"
    RIGHTS = "rights", "Problème de droits"


class Comment(models.Model):
    """A remark, or an objection when it has a type."""

    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="comments")
    version = models.ForeignKey(Version, on_delete=models.PROTECT, related_name="+")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    text = models.CharField(max_length=rules.MAX_COMMENT)
    objection = models.CharField(max_length=8, choices=Objection, blank=True)
    # Only for an objection: a correction or an administrator answered it.
    closed_at = models.DateTimeField(null=True)
    hidden_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["item", "author", "objection"],
                condition=~Q(objection="") & Q(closed_at=None),
                name="community_objection_once",
            ),
            models.CheckConstraint(
                condition=Q(closed_at=None) | ~Q(objection=""),
                name="community_only_objections_close",
            ),
        ]

    def __str__(self) -> str:
        return self.text

    @property
    def is_open(self) -> bool:
        return bool(self.objection) and self.closed_at is None


class SeriousReport(models.Model):
    class Reason(models.TextChoices):
        HATE = "hate", "Haine ou insulte"
        SEXUAL = "sexual", "Contenu sexuel"
        PERSONAL = "personal", "Données personnelles"
        DANGER = "danger", "Danger ou violence"

    class Outcome(models.TextChoices):
        ACCEPTED = "accepted", "Contenu masqué"
        REFUSED = "refused", "Contenu conservé"

    item = models.ForeignKey(
        Item, on_delete=models.PROTECT, null=True, related_name="serious_reports"
    )
    comment = models.ForeignKey(
        Comment, on_delete=models.PROTECT, null=True, related_name="serious_reports"
    )
    # What the reporter read. Another version may be reported again, the same one never.
    version = models.ForeignKey(Version, on_delete=models.PROTECT, null=True, related_name="+")
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    reason = models.CharField(max_length=8, choices=Reason)
    text = models.CharField(max_length=rules.MAX_REASON, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    outcome = models.CharField(max_length=8, choices=Outcome, blank=True)
    decided_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(item=None, version=None, comment__isnull=False)
                | Q(item__isnull=False, version__isnull=False, comment=None),
                name="community_report_one_target",
            ),
            models.CheckConstraint(
                condition=Q(outcome="", decided_at=None)
                | ~Q(outcome="") & Q(decided_at__isnull=False),
                name="community_report_decision",
            ),
            models.UniqueConstraint(
                fields=["version", "comment", "reporter"],
                name="community_report_once",
                nulls_distinct=False,
            ),
        ]

    def __str__(self) -> str:
        return self.get_reason_display()

    @property
    def target(self) -> Any:
        return self.item or self.comment
