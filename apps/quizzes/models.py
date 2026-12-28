from django.conf import settings
from django.db import models

from apps.questions.models import Question


class Quiz(models.Model):
    title = models.CharField("titre", max_length=100)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="quizzes"
    )
    shared_with = models.ManyToManyField(
        settings.AUTH_USER_MODEL, through="QuizShare", related_name="received_quizzes"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "quiz"
        verbose_name_plural = "quiz"
        ordering = ["-updated_at", "-pk"]

    def __str__(self) -> str:
        return self.title


class QuizQuestion(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="items")
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="quiz_items")
    position = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["position"]
        constraints = [
            # Deferred, so that two questions can swap their places in one transaction.
            models.UniqueConstraint(
                fields=["quiz", "position"],
                name="quiz_question_unique_position",
                deferrable=models.Deferrable.DEFERRED,
            ),
            models.UniqueConstraint(fields=["quiz", "question"], name="quiz_question_once"),
        ]

    def __str__(self) -> str:
        return f"{self.position}. {self.question}"


class QuizShare(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE)
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["quiz", "teacher"], name="quiz_share_once"),
        ]

    def __str__(self) -> str:
        return f"{self.quiz} – {self.teacher}"
