from typing import Any

from django import forms
from django.utils import timezone

from apps.accounts.models import User
from apps.classrooms.models import Classroom, current_school_year, school_year_label


class ClassroomForm(forms.ModelForm):
    start_year = forms.TypedChoiceField(label="Année scolaire", coerce=int)

    class Meta:
        model = Classroom
        fields = ["name", "start_year"]
        help_texts = {"name": "Par exemple « 9e B ». N'écrivez aucun nom d'élève."}

    def __init__(self, *args: Any, teacher: User, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.instance.teacher = teacher
        current = current_school_year(timezone.localdate())
        years = {current - 1, current, current + 1}
        if self.instance.start_year:
            years.add(self.instance.start_year)
        field = self.fields["start_year"]
        field.choices = [(year, school_year_label(year)) for year in sorted(years)]  # type: ignore[attr-defined]
        field.initial = current

    def clean(self) -> dict[str, Any]:
        # The teacher is not a field of the form, so Django does not check this rule itself.
        data = super().clean() or {}
        if not {"name", "start_year"} <= data.keys():
            return data
        same = Classroom.objects.filter(
            teacher=self.instance.teacher, name=data["name"], start_year=data["start_year"]
        )
        if same.exclude(pk=self.instance.pk).exists():
            self.add_error("name", "Cette classe existe déjà pour cette année scolaire.")
        return data
