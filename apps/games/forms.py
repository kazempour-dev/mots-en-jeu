from django import forms
from django.http import QueryDict

from apps.accounts.models import User
from apps.classrooms.models import Classroom
from apps.classrooms.selectors import classrooms_taught_by
from apps.games.models import MAX_TEAMS, MIN_TEAMS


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
    team_count = forms.TypedChoiceField(
        label="Mode de jeu",
        help_text="Les élèves sont répartis automatiquement. Une équipe marque la moyenne "
        "des points de ses membres.",
        coerce=int,
        required=False,
        empty_value=0,  # type: ignore[arg-type]
        choices=[
            (0, "Chacun pour soi"),
            *((count, f"{count} équipes") for count in range(MIN_TEAMS, MAX_TEAMS + 1)),
        ],
    )
    field_order = ["team_count", "classroom"]
