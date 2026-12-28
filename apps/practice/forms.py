from typing import Any

from django import forms

from apps.practice.selectors import practice_topics
from apps.questions.models import Topic

COUNTS = (5, 10, 20)


class TopicField(forms.ModelChoiceField):
    def label_from_instance(self, obj: Topic) -> str:
        return f"{obj.name} ({obj.question_count})"  # type: ignore[attr-defined]


class StartForm(forms.Form):
    topic = TopicField(
        label="Thème",
        required=False,
        queryset=Topic.objects.none(),
        empty_label="Tous les thèmes",
    )
    count = forms.TypedChoiceField(
        label="Nombre de questions",
        coerce=int,
        choices=[(count, str(count)) for count in COUNTS],
    )

    def __init__(self, *args: Any, level: str, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["topic"].queryset = practice_topics(level)  # type: ignore[attr-defined]
