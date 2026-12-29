from typing import Any

from django import forms

from apps.core.forms import QuestionCountField
from apps.core.selectors import practice_limits
from apps.practice.selectors import practice_topics
from apps.questions.models import Topic


class StartForm(forms.Form):
    """The template draws the choices itself, as cards."""

    topic = forms.ModelChoiceField(
        label="Thème", required=False, queryset=Topic.objects.none(), empty_label="Tous les thèmes"
    )
    # Several topics: the mix that the browser proposes from the results it keeps.
    mix = forms.ModelMultipleChoiceField(required=False, queryset=Topic.objects.none())

    def __init__(self, *args: Any, level: str, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["count"] = QuestionCountField(practice_limits())
        for name in ("topic", "mix"):
            self.fields[name].queryset = practice_topics(level)  # type: ignore[attr-defined]
