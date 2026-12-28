from django import forms
from django.http import QueryDict

from apps.accounts.models import User
from apps.questions.forms import QuestionFilterForm
from apps.quizzes.models import Quiz
from apps.quizzes.selectors import possible_recipients


class QuizForm(forms.ModelForm):
    class Meta:
        model = Quiz
        fields = ["title"]
        help_texts = {
            "title": "Les élèves le voient au grand écran, par exemple « A1 – La famille »."
        }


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
