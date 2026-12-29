from typing import Any

from django import forms
from django.http import QueryDict

from apps.accounts.models import User
from apps.classrooms.models import Classroom
from apps.classrooms.selectors import classrooms_taught_by
from apps.core.forms import QuestionCountField
from apps.core.question_count import DEFAULT_COUNT, CountLimits
from apps.core.selectors import game_limits
from apps.games.domain.modes import Mode
from apps.games.domain.pace import DEFAULT_READING, READING_CHOICES
from apps.games.models import MAX_TEAMS, MIN_TEAMS, Game, GameReport
from apps.games.services.limits import GUEST_QUESTIONS
from apps.quizzes.forms import NewQuizForm


class GameClassroomForm(forms.Form):
    classroom = forms.ModelChoiceField(
        label="Classe (facultatif)",
        help_text="Les résultats s'ajoutent au rapport de cette classe.",
        required=False,
        queryset=Classroom.objects.none(),
        empty_label="Aucune classe",
    )

    def __init__(
        self, data: QueryDict | None, *, teacher: User | None, current: Classroom | None = None
    ) -> None:
        super().__init__(data, initial={"classroom": current})
        self.fields["classroom"].queryset = (  # type: ignore[attr-defined]
            classrooms_taught_by(teacher) if teacher else Classroom.objects.none()
        )


class GameOptionsForm(forms.Form):
    """How a game is played, for everybody who creates one."""

    mode = forms.TypedChoiceField(
        label="Mode de jeu", coerce=Mode, choices=Game.Modes, initial=Mode.CLASSIQUE
    )
    team_count = forms.TypedChoiceField(
        label="Nombre d'équipes",
        help_text="Pour le mode Équipes. Les joueurs sont répartis automatiquement.",
        coerce=int,
        required=False,
        empty_value=MIN_TEAMS,  # type: ignore[arg-type]
        choices=[(count, f"{count} équipes") for count in range(MIN_TEAMS, MAX_TEAMS + 1)],
    )
    is_automatic = forms.BooleanField(
        label="Passer à la suite automatiquement",
        help_text="Quand tout le monde a répondu, ou quand le temps est fini, la bonne réponse "
        "s'affiche, puis la question suivante arrive toute seule. Une pause reste possible.",
        required=False,
    )
    auto_seconds = forms.TypedChoiceField(
        label="Temps pour lire la bonne réponse",
        coerce=int,
        required=False,
        empty_value=DEFAULT_READING,  # type: ignore[arg-type]
        initial=DEFAULT_READING,
        choices=[(seconds, f"{seconds} secondes") for seconds in READING_CHOICES],
    )

    def clean(self) -> dict[str, Any]:
        """Options of another mode are ignored, even when the page has not hidden them."""
        data = super().clean() or {}
        if data.get("mode") != Mode.EQUIPES:
            data["team_count"] = 0
        if not data.pop("is_automatic", False):
            data["auto_seconds"] = 0
        return data


class LaunchForm(GameOptionsForm, GameClassroomForm):
    is_shuffled = forms.BooleanField(
        label="Questions dans un ordre au hasard",
        help_text="Pour le mode Évaluation.",
        required=False,
    )
    whole_quiz = forms.BooleanField(label="Tout le quiz", required=False)
    field_order = (
        "mode",
        "team_count",
        "is_shuffled",
        "question_count",
        "whole_quiz",
        "is_automatic",
        "auto_seconds",
        "classroom",
    )

    def __init__(self, data: QueryDict | None, *, teacher: User, available: int) -> None:
        super().__init__(data, teacher=teacher)
        self.available = available
        # Nothing to type when the whole quiz is played, or on a page opened before the change.
        is_needed = bool(data and "question_count" in data and not data.get("whole_quiz"))
        self.fields["question_count"] = QuestionCountField(game_limits(), required=is_needed)
        self.order_fields(self.field_order)
        if not teacher.is_teacher:
            for name in ("classroom", "is_shuffled"):
                del self.fields[name]
            self.fields["mode"].choices = simple_modes()  # type: ignore[attr-defined]

    def clean(self) -> dict[str, Any]:
        data = super().clean()
        if data.get("mode") != Mode.EVALUATION:
            data["is_shuffled"] = False
        self._check_count(data)
        return data

    def _check_count(self, data: dict[str, Any]) -> None:
        limits = game_limits()
        if data.pop("whole_quiz", False):
            self.errors.pop("question_count", None)
            data["question_count"] = limits.lower(self.available, self.available)
        elif "question_count" not in self.errors:
            count = data.get("question_count") or DEFAULT_COUNT
            if limits.refuses(count, self.available):
                self.add_error("question_count", limits.sentence)
            else:
                data["question_count"] = limits.lower(count, self.available)


def simple_modes() -> list[tuple[str, str]]:
    """Without the assessment, which is for verified teachers."""
    return [choice for choice in Game.Modes.choices if choice[0] != Mode.EVALUATION]


class GuestGameForm(GameOptionsForm, NewQuizForm):
    """A game without an account. Nothing here is free text: strangers read the big screen."""

    nothing_chosen = "Choisis au moins un niveau ou un thème."
    no_question = "Ajoute le niveau ou retire le thème."

    def __init__(self, data: QueryDict | None) -> None:
        super().__init__(data, initial={"is_automatic": True})
        limits = game_limits()
        maximum = min(limits.maximum, GUEST_QUESTIONS)
        limits = CountLimits(min(limits.minimum, maximum), maximum)
        self.fields["count"] = QuestionCountField(limits)
        self.fields["mode"].choices = simple_modes()  # type: ignore[attr-defined]
        gone = "Ce thème n'a plus de question. Choisis à nouveau."
        self.fields["topics"].error_messages["invalid_choice"] = gone


class GameReportForm(forms.ModelForm):
    class Meta:
        model = GameReport
        fields = ["reason", "comment"]
        labels = {"reason": "Quel est le problème ?", "comment": "Explique (facultatif)"}
        help_texts = {"comment": "N'écris pas de nom."}
        widgets = {"reason": forms.RadioSelect, "comment": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["reason"].choices = GameReport.Reason.choices  # type: ignore[attr-defined]
        self.fields["reason"].error_messages["required"] = "Choisis une raison."
