import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.classrooms.models import Classroom
from apps.games.domain.modes import Mode
from apps.games.domain.nicknames import MAX_LENGTH
from apps.games.domain.pace import MAX_READING, MIN_READING
from apps.games.domain.scoring import Weights
from apps.games.domain.states import State
from apps.questions.domain import drafts
from apps.questions.models import Level, MediaFile, Question, QuestionType
from apps.quizzes.models import Quiz

# A choice, a text, or the places of the words of an `ordre` question.
type AnswerValue = int | str | list[int]

MIN_TEAMS = 2
MAX_TEAMS = 6


class Game(models.Model):
    class Modes(models.TextChoices):
        CLASSIQUE = Mode.CLASSIQUE.value, Mode.CLASSIQUE.label
        PRECISION = Mode.PRECISION.value, Mode.PRECISION.label
        EQUIPES = Mode.EQUIPES.value, Mode.EQUIPES.label
        EVALUATION = Mode.EVALUATION.value, Mode.EVALUATION.label

    class States(models.TextChoices):
        LOBBY = State.LOBBY.value, "Salle d'attente"
        QUESTION_OPEN = State.QUESTION_OPEN.value, "Question en cours"
        QUESTION_CLOSED = State.QUESTION_CLOSED.value, "Réponse affichée"
        LEADERBOARD = State.LEADERBOARD.value, "Classement"
        FINISHED = State.FINISHED.value, "Terminée"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    pin = models.CharField(max_length=6)
    title = models.CharField("titre", max_length=100)
    # Empty when somebody without an account created the game: only their session leads to it.
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="games"
    )
    quiz = models.ForeignKey(Quiz, on_delete=models.SET_NULL, null=True, related_name="games")
    classroom = models.ForeignKey(
        Classroom, on_delete=models.SET_NULL, null=True, related_name="games"
    )
    state = models.CharField(max_length=15, choices=States, default=States.LOBBY)
    # Grows with each change of state, so that a client can recognise old news.
    state_version = models.PositiveIntegerField(default=1)
    # Position of the last question opened. 0 in the lobby.
    current_position = models.PositiveSmallIntegerField(default=0)
    mode = models.CharField(max_length=10, choices=Modes, default=Modes.CLASSIQUE)
    # 0 except in a team game.
    team_count = models.PositiveSmallIntegerField(default=0)
    entry_locked = models.BooleanField(default=False)
    # Seconds to read each answer in a game that goes on by itself. 0: the teacher clicks.
    auto_seconds = models.PositiveSmallIntegerField(default=0)
    is_paused = models.BooleanField(default=False)
    # When the clock moves on. Empty while the game waits for the teacher or for answers.
    next_at = models.DateTimeField(null=True)
    # Played by the teacher alone, to try a quiz. Left out of every list and report.
    is_test = models.BooleanField(default=False)
    # Hosted by somebody who is not a verified teacher: smaller limits, names kept for one day.
    is_by_member = models.BooleanField(default=False)
    weight_base = models.PositiveSmallIntegerField()
    weight_speed = models.PositiveSmallIntegerField()
    weight_accuracy = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    last_activity_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)
    # When the nicknames and typed answers were erased.
    anonymised_at = models.DateTimeField(null=True)

    class Meta:
        verbose_name = "partie"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["teacher", "-created_at"], name="game_by_teacher"),
            models.Index(
                fields=["next_at"], condition=Q(next_at__isnull=False), name="game_moving_on"
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["pin"], condition=~Q(state="FINISHED"), name="game_unique_active_pin"
            ),
            models.CheckConstraint(
                condition=Q(state__in=[state.value for state in State]), name="game_valid_state"
            ),
            models.CheckConstraint(
                condition=Q(weight_base=1000 - F("weight_speed") - F("weight_accuracy")),
                name="game_weights_total",
            ),
            models.CheckConstraint(
                condition=(~Q(mode=Mode.EQUIPES.value) & Q(team_count=0))
                | Q(mode=Mode.EQUIPES.value, team_count__range=(MIN_TEAMS, MAX_TEAMS)),
                name="game_team_count",
            ),
            models.CheckConstraint(
                condition=Q(mode__in=[mode.value for mode in Mode]), name="game_valid_mode"
            ),
            models.CheckConstraint(
                condition=Q(mode__in=[mode.value for mode in Mode if mode.rewards_speed])
                | Q(weight_speed=0),
                name="game_mode_without_speed",
            ),
            models.CheckConstraint(
                condition=Q(is_test=False) | Q(classroom=None), name="game_test_without_classroom"
            ),
            models.CheckConstraint(
                condition=Q(is_by_member=False)
                | (Q(classroom=None) & ~Q(mode=Mode.EVALUATION.value)),
                name="game_of_member_is_simple",
            ),
            models.CheckConstraint(
                condition=Q(teacher__isnull=False) | Q(is_by_member=True, is_test=False, quiz=None),
                name="game_of_guest_is_simple",
            ),
            models.CheckConstraint(
                condition=Q(auto_seconds=0, is_paused=False, next_at=None)
                | Q(auto_seconds__range=(MIN_READING, MAX_READING)),
                name="game_auto_seconds",
            ),
            models.CheckConstraint(
                condition=Q(next_at=None)
                | Q(is_paused=False, state__in=["QUESTION_CLOSED", "LEADERBOARD"]),
                name="game_next_at",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def is_by_guest(self) -> bool:
        return self.teacher_id is None

    @property
    def is_competitive(self) -> bool:
        return Mode(self.mode).is_competitive

    @property
    def weights(self) -> Weights:
        return Weights(self.weight_base, self.weight_speed, self.weight_accuracy)


class GameQuestion(models.Model):
    """A copy of a question, so that later corrections never change a game."""

    class CloseReason(models.TextChoices):
        DEADLINE = "deadline", "Temps écoulé"
        ALL_ANSWERED = "all_answered", "Tout le monde a répondu"
        TEACHER = "teacher", "Fermée par l'enseignant"
        # The game ended while the question was open. It counts for nobody.
        CANCELLED = "cancelled", "Annulée"

    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="questions")
    original = models.ForeignKey(
        Question, on_delete=models.SET_NULL, null=True, related_name="game_copies"
    )
    position = models.PositiveSmallIntegerField()
    type = models.CharField(max_length=9, choices=QuestionType)
    level = models.CharField(max_length=2, choices=Level)
    topic_name = models.CharField(max_length=60)
    statement = models.CharField(max_length=drafts.MAX_STATEMENT)
    # For `qcm`, the choices. For `ordre`, the words in the shuffled order that everybody sees.
    choices = models.JSONField(default=list)
    correct_choice = models.PositiveSmallIntegerField(null=True)
    accepted_answers = models.JSONField(default=list)
    strict_accents = models.BooleanField(default=False)
    explanation = models.CharField(max_length=drafts.MAX_EXPLANATION, blank=True)
    image = models.ForeignKey(MediaFile, on_delete=models.PROTECT, null=True, related_name="+")
    audio = models.ForeignKey(MediaFile, on_delete=models.PROTECT, null=True, related_name="+")
    time_limit = models.PositiveSmallIntegerField()
    # When players may answer: a few seconds after the teacher's click.
    opened_at = models.DateTimeField(null=True)
    # When the clock sent the question, at the end of the countdown.
    announced_at = models.DateTimeField(null=True)
    deadline = models.DateTimeField(null=True)
    closed_at = models.DateTimeField(null=True)
    close_reason = models.CharField(max_length=12, choices=CloseReason, blank=True)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["game", "position"], name="game_question_unique_position"
            ),
            models.CheckConstraint(
                condition=Q(time_limit__range=(drafts.MIN_TIME, drafts.MAX_TIME)),
                name="game_question_time_limit",
            ),
        ]
        indexes = [
            models.Index(
                fields=["deadline"],
                condition=Q(closed_at=None, deadline__isnull=False),
                name="game_question_open",
            )
        ]

    def __str__(self) -> str:
        return self.statement


class ChoicePicture(models.Model):
    """A choice of a `qcm_image` question. Its name stays in `GameQuestion.choices`."""

    question = models.ForeignKey(
        GameQuestion, on_delete=models.CASCADE, related_name="choice_pictures"
    )
    position = models.PositiveSmallIntegerField()
    image = models.ForeignKey(MediaFile, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["question", "position"], name="choice_picture_unique_position"
            ),
            models.CheckConstraint(
                condition=Q(position__range=(1, drafts.MAX_CHOICES)),
                name="choice_picture_position_range",
            ),
        ]

    def __str__(self) -> str:
        return str(self.image)


class Team(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="teams")
    position = models.PositiveSmallIntegerField()
    score = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["game", "position"], name="team_unique_position"),
            models.CheckConstraint(
                condition=Q(position__range=(1, MAX_TEAMS)), name="team_position_range"
            ),
        ]

    def __str__(self) -> str:
        return f"Équipe {self.position}"


class Player(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="players")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, null=True, related_name="players")
    nickname = models.CharField(max_length=MAX_LENGTH)
    nickname_key = models.CharField(max_length=MAX_LENGTH * 3)
    # No longer used: players now have the first letter of their name. The column stays for one
    # release, so that the previous version still works if the server has to go back to it.
    avatar = models.CharField(max_length=20, default="renard")
    token_hash = models.CharField(max_length=64, unique=True)
    score = models.PositiveIntegerField(default=0)
    joined_at = models.DateTimeField(auto_now_add=True)
    removed_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["joined_at", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["game", "nickname_key"], name="player_unique_nickname")
        ]

    def __str__(self) -> str:
        return self.nickname


class Participation(models.Model):
    """One player facing one question, created when the question opens.

    It exists even without an answer, so that a missed question still counts.
    """

    question = models.ForeignKey(
        GameQuestion, on_delete=models.CASCADE, related_name="participations"
    )
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="participations")
    was_present = models.BooleanField()
    # Both stay empty until the question closes, so nothing can leak before.
    quality = models.DecimalField(max_digits=2, decimal_places=1, null=True)
    points = models.PositiveSmallIntegerField(null=True)
    understood = models.BooleanField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["player", "question"], name="participation_once_per_question"
            ),
            models.CheckConstraint(
                condition=Q(quality=None) | Q(quality__in=["0", "0.5", "1"]),
                name="participation_quality_values",
            ),
            models.CheckConstraint(
                condition=Q(points=None) | Q(points__lte=1000), name="participation_points_max"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.player} – {self.question}"


class GameReport(models.Model):
    """« Signaler cette partie »: a player warns the administrators. Nobody sees who."""

    class Reason(models.TextChoices):
        RUDE = "rude", "Des mots ou des images choquants"
        PERSONAL = "personal", "Des informations sur une personne"
        MISUSE = "misuse", "Ce n'est pas un jeu de français"
        OTHER = "other", "Autre chose"

    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="reports")
    player = models.ForeignKey(Player, on_delete=models.SET_NULL, null=True, related_name="+")
    reason = models.CharField("raison", max_length=8, choices=Reason)
    comment = models.CharField("précision", max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["game", "player"], name="game_report_once"),
            models.CheckConstraint(
                condition=Q(reason__in=["rude", "personal", "misuse", "other"]),
                name="game_report_reason",
            ),
        ]

    def __str__(self) -> str:
        return self.get_reason_display()


class Answer(models.Model):
    """What a player sent. The one-to-one link allows a single answer per question."""

    participation = models.OneToOneField(
        Participation, on_delete=models.CASCADE, related_name="answer"
    )
    value = models.JSONField()
    received_at = models.DateTimeField()
    elapsed_ms = models.PositiveIntegerField()

    def __str__(self) -> str:
        return str(self.value)
