from typing import Any

from django import forms
from django.http import QueryDict

from apps.accounts.forms import PublicNameField, RulesField
from apps.accounts.models import User
from apps.community.domain import rules
from apps.community.models import KINDS, Content, Objection, SeriousReport
from apps.community.selectors import ItemFilters
from apps.community.services.writing import Writing
from apps.questions.domain.drafts import Kind, clean_sentence
from apps.questions.forms import QUESTION_FORMS, PictureSelect, QuestionForm, TopicSelect
from apps.questions.models import Level, MediaFile, Question, Topic
from apps.quizzes.models import Quiz

# Nothing to choose here: no upload, no audio, and one licence for everybody.
REMOVED_FIELDS = ("audio", "source", "licence", "attribution", "source_url", "modified")
RIGHTS_LABEL = (
    f"Ce contenu est de moi ou libre de droits, et je le publie sous la licence {rules.LICENCE}."
)


def _rights_field() -> forms.BooleanField:
    return forms.BooleanField(
        label=RIGHTS_LABEL,
        error_messages={"required": "Cochez cette case pour publier."},
    )


def _reason_field() -> forms.CharField:
    return forms.CharField(
        label="Raison du changement",
        max_length=rules.MAX_REASON,
        help_text="Une phrase. Elle reste dans l'historique, visible par les membres.",
    )


def make_question_form(
    kind: Kind,
    data: QueryDict | None,
    *,
    user: User,
    initial: dict[str, Any] | None = None,
    is_change: bool = False,
) -> QuestionForm:
    """The form of the teachers, without what the community may not do."""
    form = QUESTION_FORMS[kind](
        data, instance=Question(type=kind.value), editor=user, initial=initial or {}
    )
    for name in REMOVED_FIELDS:
        form.fields.pop(name, None)
    library = MediaFile.objects.filter(is_shared=True, kind=MediaFile.Kind.IMAGE).order_by("name")
    for field in form.fields.values():
        if isinstance(field.widget, PictureSelect) and not isinstance(field.widget, TopicSelect):
            field.queryset = library  # type: ignore[attr-defined]
    form.fields["topic"].queryset = _active_topics()  # type: ignore[attr-defined]
    if is_change:
        form.fields["reason"] = _reason_field()
    form.fields["rights"] = _rights_field()
    return form


def read_question(form: QuestionForm) -> Writing:
    data = form.cleaned_data
    return Writing(
        level=data["level"],
        topic=data["topic"],
        draft=form.draft,
        image=data.get("image"),
        pictures=form.pictures,
    )


def question_initial(content: Content | Question) -> dict[str, Any]:
    """Fill the form with an existing question, of the community or of a teacher."""
    draft = content.to_draft()
    if isinstance(content, Content):
        image, pictures = content.chosen_image, content.picture_choices
    else:
        image, pictures = content.image, content.pictures
    initial: dict[str, Any] = {
        "level": content.level,
        "topic": content.topic,
        "statement": draft.statement,
        "strict_accents": draft.strict_accents,
        "explanation": draft.explanation,
        "time_limit": draft.time_limit,
        "correct_choice": draft.correct_choice,
        "answers": "\n".join(draft.answers),
        "image": image,
    }
    initial |= {f"choice_{n}": text for n, text in enumerate(draft.choices, start=1)}
    initial |= {f"picture_{n}": picture for n, picture in enumerate(pictures, start=1)}
    return initial


def _active_topics() -> Any:
    return Topic.objects.filter(is_active=True).select_related("image")


class ResourceForm(forms.Form):
    level = forms.ChoiceField(label="Niveau", choices=Level.choices)
    topic = forms.ModelChoiceField(label="Thème", queryset=Topic.objects.none())
    title = forms.CharField(label="Titre", max_length=rules.MAX_TITLE)
    text = forms.CharField(
        label="Texte",
        max_length=rules.MAX_RESOURCE,
        widget=forms.Textarea(attrs={"rows": 10}),
        help_text=f"Une règle, une astuce ou un petit texte. "
        f"De {rules.MIN_RESOURCE} à {rules.MAX_RESOURCE} caractères.",
    )
    link = forms.CharField(
        label="Lien (facultatif)",
        required=False,
        max_length=rules.MAX_LINK,
        widget=forms.URLInput,
    )

    def __init__(
        self, *args: Any, allowed_sites: list[str], is_change: bool = False, **kwargs: Any
    ) -> None:
        super().__init__(*args, **kwargs)
        self.fields["topic"].queryset = _active_topics()  # type: ignore[attr-defined]
        self.allowed_sites = allowed_sites
        self.fields["link"].help_text = "Une adresse « https:// » d'un de ces sites : " + ", ".join(
            allowed_sites
        )
        if is_change:
            self.fields["reason"] = _reason_field()
        self.fields["rights"] = _rights_field()

    def clean_link(self) -> str:
        link: str = self.cleaned_data["link"]
        if link and (problem := rules.link_problem(link, self.allowed_sites)):
            raise forms.ValidationError(problem)
        return link

    def read(self) -> Writing:
        data = self.cleaned_data
        return Writing(
            level=data["level"],
            topic=data["topic"],
            title=clean_sentence(data["title"]),
            # Line breaks matter in a longer text, unlike in a question.
            text="\n".join(clean_sentence(line) for line in data["text"].splitlines()).strip(),
            link=data["link"],
        )


def resource_initial(content: Content) -> dict[str, Any]:
    return {
        "level": content.level,
        "topic": content.topic,
        "title": content.statement,
        "text": content.text,
        "link": content.link,
    }


class JoinForm(forms.Form):
    public_name = PublicNameField()
    rules = RulesField()

    def __init__(self, *args: Any, user: User, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.initial["public_name"] = user.public_name
        # Another instance: a refused name must not appear in the page.
        self.fields["public_name"].user = user  # type: ignore[attr-defined]


class ItemFilterForm(forms.Form):
    text = forms.CharField(label="Rechercher", required=False, max_length=100)
    kind = forms.ChoiceField(label="Type", required=False, choices=[("", "Tous"), *KINDS])
    level = forms.ChoiceField(
        label="Niveau", required=False, choices=[("", "Tous"), *Level.choices]
    )
    topic = forms.ModelChoiceField(
        label="Thème", required=False, queryset=Topic.objects.all(), empty_label="Tous"
    )

    def filters(self) -> ItemFilters:
        """An invalid value in the address is ignored."""
        self.is_valid()
        return ItemFilters(**{name: value for name, value in self.cleaned_data.items() if value})


class CommentForm(forms.Form):
    text = forms.CharField(
        label="Votre commentaire",
        max_length=rules.MAX_COMMENT,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    objection = forms.ChoiceField(
        label="Est-ce une objection ?",
        required=False,
        choices=[("", "Non, un simple commentaire"), *Objection.choices],
        help_text="Une objection demande une correction. Expliquez-la dans le commentaire.",
    )


class SeriousReportForm(forms.Form):
    reason = forms.ChoiceField(
        label="Motif", choices=[("", "Choisissez"), *SeriousReport.Reason.choices]
    )
    text = forms.CharField(
        label="Précision (facultatif)",
        required=False,
        max_length=rules.MAX_REASON,
        help_text="Seuls les administrateurs la lisent.",
        widget=forms.Textarea(attrs={"rows": 2}),
    )


class RestoreForm(forms.Form):
    reason = _reason_field()


class QuizChoiceForm(forms.Form):
    quiz = forms.ModelChoiceField(label="Quiz", queryset=Quiz.objects.none())
    number = forms.IntegerField(widget=forms.HiddenInput)

    def __init__(self, *args: Any, teacher: User, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        own = Quiz.objects.filter(owner=teacher)
        self.fields["quiz"].queryset = own  # type: ignore[attr-defined]
