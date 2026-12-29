from typing import Any, ClassVar

from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.db.models import QuerySet, TextChoices

from apps.accounts.models import User
from apps.core.selectors import list_blocked_words
from apps.core.wording import contains_blocked_word
from apps.questions.domain.csv_example import EXAMPLES
from apps.questions.domain.drafts import (
    MAX_CHOICES,
    Kind,
    Part,
    QuestionDraft,
    clean_sentence,
    clean_text,
    validate_draft,
)
from apps.questions.models import (
    Collection,
    ErrorReport,
    Level,
    MediaFile,
    Question,
    QuestionType,
    Source,
    Status,
    Topic,
)
from apps.questions.selectors import QuestionFilters, visible_media
from apps.questions.services.imports import check_source_url

TEACHER_ATTRIBUTION = EXAMPLES[0]["attribution"]


def _library_pictures(user: User) -> QuerySet[MediaFile]:
    return visible_media(user).filter(kind=MediaFile.Kind.IMAGE).order_by("name")


class PictureSelect(forms.Select):
    """A list of pictures. Each option carries what the page needs to show it."""

    def picture_of(self, item: Any) -> MediaFile | None:
        picture: MediaFile = item
        return picture

    def __init__(self, attrs: dict[str, Any] | None = None, **options: Any) -> None:
        super().__init__({"data-pictures": True} | (attrs or {}), **options)

    def create_option(self, name: str, value: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
        option: dict[str, Any] = super().create_option(name, value, *args, **kwargs)
        item = getattr(value, "instance", None)
        if item and (picture := self.picture_of(item)):
            option["attrs"] |= {
                "data-address": picture.file.url,
                "data-text": picture.alternative_text,
                "data-name": picture.name,
            }
        return option


class TopicSelect(PictureSelect):
    """Each topic carries its illustration, for the live preview only."""

    def __init__(self) -> None:
        super().__init__({"data-pictures": False})

    def picture_of(self, item: Any) -> MediaFile | None:
        picture: MediaFile | None = item.image
        return picture


class QuestionForm(forms.ModelForm):
    """Common part of the question forms. Subclasses describe the answer."""

    kind: ClassVar[Kind]
    # Form field that shows the errors of each part of the question.
    field_of_part: ClassVar[dict[Part, str]]
    # Already right for a question that the teacher writes: folded under « Plus d'options ».
    optional_fields = (
        "time_limit",
        "audio",
        "source",
        "licence",
        "attribution",
        "source_url",
        "modified",
    )

    source_url = forms.URLField(
        label="Adresse web du contenu",
        required=False,
        assume_scheme="https",
        max_length=500,
        help_text="Obligatoire si la question vient d'un autre site. Vide pour vos questions.",
    )

    topic = forms.ModelChoiceField(
        label="Thème",
        queryset=Topic.objects.select_related("image"),
        widget=TopicSelect,
        help_text="Sert à retrouver la question et à classer les résultats dans les rapports.",
    )

    class Meta:
        model = Question
        fields = [
            "level",
            "topic",
            "statement",
            "strict_accents",
            "explanation",
            "time_limit",
            "image",
            "audio",
            "source",
            "licence",
            "attribution",
            "source_url",
            "modified",
        ]
        widgets = {
            "statement": forms.Textarea(attrs={"rows": 3}),
            "explanation": forms.Textarea(attrs={"rows": 2}),
            "image": PictureSelect,
        }
        help_texts = {
            "level": "A1 : débutant. A2 : phrases simples. B1 : plus autonome. "
            "B2 : discute avec aisance. C1 : maîtrise les nuances.",
            "statement": "Une phrase courte et claire. Pour un trou, écrivez « ___ ».",
            "time_limit": "De 5 à 120. Comptez 20 secondes pour un choix, 30 à 40 pour écrire.",
            "audio": "Un fichier de la médiathèque. Le son sort du grand écran.",
            "source": "Laissez « Création originale » si vous avez écrit la question.",
            "modified": "Cochez si vous avez changé un contenu pris ailleurs.",
            "image": "Une image de la médiathèque. Sans image, l'illustration du thème s'affiche. "
            "L'image ne doit jamais donner la réponse.",
            "licence": "Le droit d'utiliser le contenu. Laissez vide pour reprendre celui de "
            "la source.",
            "attribution": "Qui a écrit la question. Ce texte est public. Vide pour vos "
            f"questions : « {TEACHER_ATTRIBUTION} ».",
        }

    def __init__(self, *args: Any, editor: User, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.editor = editor
        for field in self.fields.values():
            if isinstance(field.widget, PictureSelect) and not isinstance(
                field.widget, TopicSelect
            ):
                field.queryset = _library_pictures(editor)  # type: ignore[attr-defined]
        self.fields["audio"].queryset = visible_media(editor).filter(  # type: ignore[attr-defined]
            kind=MediaFile.Kind.AUDIO
        )
        if self.kind is not Kind.TEXTE:
            del self.fields["strict_accents"]
        if self.instance.pk:
            self.initial.update(self.answer_initial(self.instance.to_draft()))
        else:
            # The empty question already fills `initial` with empty values.
            original = Source.objects.filter(is_original=True).first()
            self.initial["source"] = self.initial.get("source") or original
        self.draft: QuestionDraft | None = None

    @property
    def main_fields(self) -> list[forms.BoundField]:
        return [field for field in self if field.name not in self.optional_fields]

    @property
    def extra_fields(self) -> list[forms.BoundField]:
        return [field for field in self if field.name in self.optional_fields]

    @property
    def has_extra_error(self) -> bool:
        return any(name in self.errors for name in self.optional_fields)

    def answer_initial(self, draft: QuestionDraft) -> dict[str, Any]:
        raise NotImplementedError

    def answer_values(self) -> dict[str, Any]:
        """Return the answer fields of the draft."""
        raise NotImplementedError

    @property
    def pictures(self) -> list[MediaFile]:
        """The choices of a `qcm_image` question."""
        return []

    def clean_topic(self) -> Topic:
        topic: Topic = self.cleaned_data["topic"]
        if not topic.is_active and topic.pk != self.instance.topic_id:
            raise forms.ValidationError("Ce thème est inactif. Choisissez-en un autre.")
        return topic

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        self._clean_source(data)
        draft = QuestionDraft(
            kind=self.kind,
            statement=clean_sentence(data.get("statement", "")),
            strict_accents=data.get("strict_accents", False),
            explanation=clean_sentence(data.get("explanation", "")),
            time_limit=data.get("time_limit") or self.instance.time_limit,
            **self.answer_values(),
        )
        texts = (draft.statement, *draft.choices, *draft.answers, draft.explanation)
        if not self.editor.is_teacher and contains_blocked_word(
            " ".join(texts), list_blocked_words()
        ):
            self.add_error("statement", "Un mot de cette question n'est pas accepté sur ce site.")
        for error in validate_draft(draft):
            name = self.field_of_part.get(error.part, error.part.value)
            if name not in self.errors:
                self.add_error(name, error.message)
        self.draft = draft
        return data

    def _clean_source(self, data: dict[str, Any]) -> None:
        source = data.get("source")
        if source is None:
            return
        data["licence"] = data.get("licence") or source.default_licence
        # The original source names the AI that wrote the questions of the project.
        is_own = source.is_original and self.instance.pk is None
        default = TEACHER_ATTRIBUTION if is_own else source.default_attribution
        data["attribution"] = data.get("attribution") or default
        if "source_url" in data and (problem := check_source_url(source, data["source_url"])):
            self.add_error("source_url", problem[0].upper() + problem[1:])


def _picture_field(number: int) -> forms.ModelChoiceField:
    return forms.ModelChoiceField(
        label=f"Image {number}", queryset=MediaFile.objects.none(), widget=PictureSelect
    )


class QcmForm(QuestionForm):
    kind = Kind.QCM
    field_of_part = {Part.CHOICES: "choice_1"}

    choice_1 = forms.CharField(label="Choix 1", required=False)
    choice_2 = forms.CharField(label="Choix 2", required=False)
    choice_3 = forms.CharField(label="Choix 3 (facultatif)", required=False)
    choice_4 = forms.CharField(label="Choix 4 (facultatif)", required=False)
    correct_choice = forms.TypedChoiceField(
        label="Bonne réponse",
        coerce=int,
        empty_value=None,
        choices=[("", "Choisissez"), *((n, f"Choix {n}") for n in range(1, MAX_CHOICES + 1))],
        help_text="Une seule réponse doit être juste. Vérifiez que les autres sont vraiment "
        "fausses.",
    )

    field_order = [
        "level",
        "topic",
        "statement",
        "choice_1",
        "choice_2",
        "choice_3",
        "choice_4",
        "correct_choice",
    ]

    def answer_initial(self, draft: QuestionDraft) -> dict[str, Any]:
        choices = {f"choice_{n}": text for n, text in enumerate(draft.choices, start=1)}
        return choices | {"correct_choice": draft.correct_choice}

    def answer_values(self) -> dict[str, Any]:
        choices = (
            clean_sentence(self.cleaned_data.get(f"choice_{number}", ""))
            for number in range(1, MAX_CHOICES + 1)
        )
        return {
            "choices": tuple(choices),
            "correct_choice": self.cleaned_data.get("correct_choice"),
        }


class QcmImageForm(QuestionForm):
    kind = Kind.QCM_IMAGE
    field_of_part = {Part.CHOICES: "picture_1"}

    picture_1 = _picture_field(1)
    picture_2 = _picture_field(2)
    picture_3 = _picture_field(3)
    picture_4 = _picture_field(4)
    correct_choice = forms.TypedChoiceField(
        label="Bonne réponse",
        coerce=int,
        empty_value=None,
        choices=[("", "Choisissez"), *((n, f"Image {n}") for n in range(1, MAX_CHOICES + 1))],
        help_text="Une seule image doit être juste.",
    )

    field_order = [
        "level",
        "topic",
        "statement",
        "picture_1",
        "picture_2",
        "picture_3",
        "picture_4",
        "correct_choice",
    ]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # A picture for the statement as well would be one too many on a phone.
        del self.fields["image"]

    def answer_initial(self, draft: QuestionDraft) -> dict[str, Any]:
        pictures = {
            f"picture_{choice.position}": choice.image_id for choice in self.instance.choices.all()
        }
        return pictures | {"correct_choice": draft.correct_choice}

    @property
    def pictures(self) -> list[MediaFile]:
        """Pictures in the order of the choices."""
        names = (f"picture_{number}" for number in range(1, MAX_CHOICES + 1))
        return [picture for name in names if (picture := self.cleaned_data.get(name))]

    def answer_values(self) -> dict[str, Any]:
        return {
            "choices": tuple(picture.label for picture in self.pictures),
            "correct_choice": self.cleaned_data.get("correct_choice"),
        }


class LinesForm(QuestionForm):
    """Forms where the answer is a list with one item per line."""

    field_of_part = {Part.ANSWERS: "answers"}

    answers = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))
    field_order = ["level", "topic", "statement", "answers"]

    def answer_initial(self, draft: QuestionDraft) -> dict[str, Any]:
        return {"answers": "\n".join(draft.answers)}

    def answer_values(self) -> dict[str, Any]:
        lines = self.cleaned_data.get("answers", "").splitlines()
        return {"answers": tuple(text for line in lines if (text := clean_text(line)))}


class TexteForm(LinesForm):
    kind = Kind.TEXTE

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["answers"].label = "Réponses acceptées"
        self.fields["answers"].help_text = (
            "Une réponse par ligne, par exemple « petit » puis « petite ». "
            "Les majuscules ne comptent pas."
        )


class OrdreForm(LinesForm):
    kind = Kind.ORDRE

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["answers"].label = "Mots dans le bon ordre"
        self.fields[
            "answers"
        ].help_text = "Un mot par ligne, avec la ponctuation. Un seul ordre doit être possible."
        if not self.initial.get("statement"):
            self.initial["statement"] = "Remets les mots dans le bon ordre."


QUESTION_FORMS: dict[str, type[QuestionForm]] = {
    Kind.QCM.value: QcmForm,
    Kind.QCM_IMAGE.value: QcmImageForm,
    Kind.TEXTE.value: TexteForm,
    Kind.ORDRE.value: OrdreForm,
}


class QuestionFilterForm(forms.Form):
    text = forms.CharField(label="Rechercher", required=False, max_length=100)
    status = forms.ChoiceField(
        label="Statut", required=False, choices=[("", "Toutes, sauf archivées"), *Status.choices]
    )
    level = forms.ChoiceField(
        label="Niveau", required=False, choices=[("", "Tous"), *Level.choices]
    )
    topic = forms.ModelChoiceField(
        label="Thème", required=False, queryset=Topic.objects.all(), empty_label="Tous"
    )
    type = forms.ChoiceField(
        label="Type", required=False, choices=[("", "Tous"), *QuestionType.choices]
    )
    source = forms.ModelChoiceField(
        label="Source", required=False, queryset=Source.objects.all(), empty_label="Toutes"
    )
    collection = forms.ChoiceField(
        label="Espace",
        required=False,
        choices=[
            ("", "Tous"),
            (Collection.OFFICIAL.value, "Questions officielles"),
            (Collection.TEACHER.value, "Mes questions"),
        ],
    )

    def filters(self) -> QuestionFilters:
        """An invalid value in the address is ignored."""
        self.is_valid()
        return QuestionFilters(
            **{name: value for name, value in self.cleaned_data.items() if value}
        )


class TopicForm(forms.ModelForm):
    class Meta:
        model = Topic
        fields = ["name", "is_active", "image"]
        widgets = {"image": PictureSelect}

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # Every visitor sees the illustration of a topic.
        shared = MediaFile.objects.filter(is_shared=True, kind=MediaFile.Kind.IMAGE)
        self.fields["image"].queryset = shared.order_by("name")  # type: ignore[attr-defined]

    def clean_name(self) -> str:
        return clean_text(self.cleaned_data["name"])


class SourceForm(forms.ModelForm):
    url = forms.URLField(label="Site web", required=False, assume_scheme="https", max_length=500)

    class Meta:
        model = Source
        fields = ["name", "is_original", "default_licence", "default_attribution", "url"]

    def clean_name(self) -> str:
        return clean_text(self.cleaned_data["name"])


class Origin(TextChoices):
    """The only pictures that the site accepts."""

    OWN = "Image personnelle", "Je l'ai faite moi-même"
    CC0 = "CC0", "Licence CC0"
    PUBLIC_DOMAIN = "Domaine public", "Domaine public"


class ImageForm(forms.Form):
    """A new image, with everything that the page of sources and licences needs."""

    file = forms.FileField(
        label="Nouvelle image",
        help_text="JPEG, PNG ou WebP, 2 Mo maximum. Pas de logo, pas de personne reconnaissable.",
        widget=forms.ClearableFileInput(
            attrs={"data-pictures": True, "accept": "image/jpeg,image/png,image/webp"}
        ),
    )
    alternative_text = forms.CharField(
        label="Description de l'image",
        max_length=250,
        help_text="Pour les élèves qui ne la voient pas. Ne donnez pas la réponse.",
    )
    licence = forms.ChoiceField(
        label="Origine", choices=[("", "Choisissez"), *Origin.choices], required=False
    )
    author = forms.CharField(
        label="Auteur",
        required=False,
        max_length=120,
        help_text="Obligatoire si l'image n'est pas de vous. Ce nom est public.",
    )
    source_url = forms.URLField(
        label="Page d'origine",
        required=False,
        assume_scheme="https",
        max_length=500,
        help_text="La page où l'on peut vérifier la licence.",
    )

    def clean_file(self) -> UploadedFile:
        file: UploadedFile = self.cleaned_data["file"]
        if file.name and len(file.name) > 100:
            raise forms.ValidationError("Le nom du fichier est trop long.")
        return file

    def clean(self) -> dict[str, Any]:
        data: dict[str, Any] = super().clean() or self.cleaned_data
        if self.is_image:
            self._clean_origin(data)
        return data

    @property
    def is_image(self) -> bool:
        return True

    def _clean_origin(self, data: dict[str, Any]) -> None:
        if not data.get("licence"):
            self.add_error("licence", "Dites d'où vient l'image.")
        elif data["licence"] != Origin.OWN:
            for name in ("author", "source_url"):
                if not data.get(name) and name not in self.errors:
                    self.add_error(name, "Obligatoire si l'image n'est pas de vous.")


class MediaForm(ImageForm):
    """The same for the media library, which also accepts audio."""

    kind = forms.ChoiceField(label="Type de fichier", choices=MediaFile.Kind.choices)
    field_order = ["kind"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        file = self.fields["file"]
        file.label = "Fichier"
        file.help_text = (
            "Image JPEG, PNG ou WebP : 2 Mo maximum. Audio MP3, OGG ou M4A : 5 Mo maximum."
        )
        del file.widget.attrs["accept"]
        self.fields["alternative_text"].required = False

    @property
    def is_image(self) -> bool:
        return self.cleaned_data.get("kind") == MediaFile.Kind.IMAGE

    def _clean_origin(self, data: dict[str, Any]) -> None:
        super()._clean_origin(data)
        if not data.get("alternative_text"):
            self.add_error("alternative_text", "Décrivez l'image en quelques mots.")


class ImportForm(forms.Form):
    file = forms.FileField(
        label="Fichier CSV",
        help_text="Le fichier que vous avez enregistré au format « CSV UTF-8 ».",
    )


class ErrorReportForm(forms.ModelForm):
    class Meta:
        model = ErrorReport
        fields = ["comment"]
        widgets = {"comment": forms.Textarea(attrs={"rows": 3})}


class PupilErrorReportForm(ErrorReportForm):
    """The same form for the public pages, which say « tu »."""

    class Meta(ErrorReportForm.Meta):
        help_texts = {"comment": "Facultatif. N'écris pas ton nom."}
