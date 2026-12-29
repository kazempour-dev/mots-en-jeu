from typing import Any

from django import forms
from django.http import QueryDict

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.questions.forms import QuestionFilterForm
from apps.questions.models import Level, Topic
from apps.questions.selectors import practice_questions
from apps.quizzes.models import Quiz
from apps.quizzes.selectors import possible_recipients
from apps.quizzes.services import check_title


class QuizForm(forms.ModelForm):
    class Meta:
        model = Quiz
        fields = ["title"]
        help_texts = {
            "title": "Les joueurs le voient au grand écran, par exemple « A1 – La famille »."
        }

    def clean_title(self) -> str:
        try:
            return check_title(self.cleaned_data["title"])
        except BusinessError as error:
            raise forms.ValidationError(str(error)) from None


class NewQuizForm(forms.Form):
    """An automatic quiz. The template draws the choices itself, as cards."""

    COUNTS = (5, 10, 15, 20)
    DEFAULT_COUNT = 10

    levels = forms.MultipleChoiceField(label="Niveaux", required=False, choices=Level)
    topics = forms.ModelMultipleChoiceField(
        label="Thèmes",
        required=False,
        queryset=Topic.objects.none(),
        error_messages={"invalid_choice": "Ce thème n'a plus de question. Choisissez à nouveau."},
    )
    count = forms.TypedChoiceField(
        label="Nombre de questions",
        coerce=int,
        choices=[(count, str(count)) for count in COUNTS],
        initial=DEFAULT_COUNT,
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        with_questions = Topic.objects.filter(question__in=practice_questions()).distinct()
        self.fields["topics"].queryset = with_questions  # type: ignore[attr-defined]

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        levels, topics = data.get("levels"), data.get("topics")
        if self.errors:
            return data
        if not levels and not topics:
            raise forms.ValidationError("Choisissez au moins un niveau ou un thème.")
        if levels and topics:
            asked = practice_questions().filter(level__in=levels)
            empty = topics.exclude(question__in=asked).values_list("name", flat=True)
            if empty:
                raise forms.ValidationError(
                    f"Aucune question à ce niveau pour : {', '.join(empty)}. "
                    "Ajoutez le niveau ou retirez le thème."
                )
        return data


class TeacherChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, obj: User) -> str:
        return obj.name


class ShareForm(forms.Form):
    teachers = TeacherChoiceField(
        label="Enseignants",
        required=False,
        queryset=User.objects.none(),
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, data: QueryDict | None, *, quiz: Quiz) -> None:
        super().__init__(data, initial={"teachers": quiz.shared_with.all()})
        self.fields["teachers"].queryset = possible_recipients(quiz)  # type: ignore[attr-defined]


class AddQuestionsFilterForm(QuestionFilterForm):
    def __init__(self, data: QueryDict) -> None:
        super().__init__(data)
        # Only published questions are offered, so there is no status to choose.
        del self.fields["status"]
