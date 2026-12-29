from typing import Any

from django import forms
from django.http import QueryDict

from apps.accounts.models import User
from apps.classrooms.models import Classroom
from apps.classrooms.selectors import classrooms_taught_by
from apps.games.domain.modes import Mode
from apps.games.models import MAX_TEAMS, MIN_TEAMS, Game, GameReport

QUESTION_COUNTS = (5, 10, 15, 20)
DEFAULT_COUNT = 10


class GameClassroomForm(forms.Form):
    classroom = forms.ModelChoiceField(
        label="Classe (facultatif)",
        help_text="Les résultats s'ajoutent au rapport de cette classe.",
        required=False,
        queryset=Classroom.objects.none(),
        empty_label="Aucune classe",
    )

    def __init__(
        self, data: QueryDict | None, *, teacher: User, current: Classroom | None = None
    ) -> None:
        super().__init__(data, initial={"classroom": current})
        self.fields["classroom"].queryset = classrooms_taught_by(teacher)  # type: ignore[attr-defined]


class LaunchForm(GameClassroomForm):
    mode = forms.TypedChoiceField(
        label="Mode de jeu", coerce=Mode, choices=Game.Modes, initial=Mode.CLASSIQUE
    )
    team_count = forms.TypedChoiceField(
        label="Nombre d'équipes",
        help_text="Pour le mode Équipes. Les élèves sont répartis automatiquement.",
        coerce=int,
        required=False,
        empty_value=MIN_TEAMS,  # type: ignore[arg-type]
        choices=[(count, f"{count} équipes") for count in range(MIN_TEAMS, MAX_TEAMS + 1)],
    )
    is_shuffled = forms.BooleanField(
        label="Questions dans un ordre au hasard",
        help_text="Pour le mode Évaluation.",
        required=False,
    )
    question_count = forms.TypedChoiceField(
        label="Nombre de questions",
        help_text="Si le quiz en contient plus, le site en tire au hasard, de types variés.",
        coerce=int,
        required=False,
        empty_value=DEFAULT_COUNT,  # type: ignore[arg-type]
        initial=DEFAULT_COUNT,
        choices=[*((count, str(count)) for count in QUESTION_COUNTS), (0, "Tout le quiz")],
    )
    field_order = ("mode", "team_count", "is_shuffled", "question_count", "classroom")

    def __init__(self, data: QueryDict | None, *, teacher: User) -> None:
        super().__init__(data, teacher=teacher)
        if not teacher.is_teacher:
            for name in ("classroom", "is_shuffled"):
                del self.fields[name]
            simple = [choice for choice in Game.Modes.choices if choice[0] != Mode.EVALUATION]
            self.fields["mode"].choices = simple  # type: ignore[attr-defined]

    def clean(self) -> dict[str, Any]:
        """Options of another mode are ignored, even when the page has not hidden them."""
        data = super().clean() or {}
        if data.get("mode") != Mode.EQUIPES:
            data["team_count"] = 0
        if data.get("mode") != Mode.EVALUATION:
            data["is_shuffled"] = False
        return data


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
