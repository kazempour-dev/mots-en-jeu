from django import forms
from django.db.models import QuerySet
from django.http import QueryDict
from django.utils.formats import date_format
from django.utils.timezone import localtime

from apps.games.models import Game


class GameField(forms.ModelChoiceField):
    def label_from_instance(self, obj: Game) -> str:
        assert obj.finished_at  # noqa: S101 - the list only holds finished games
        return f"{date_format(localtime(obj.finished_at), 'j F Y, H:i')} – {obj.title}"


class ComparisonForm(forms.Form):
    avant = GameField(label="Avant", queryset=Game.objects.none())
    apres = GameField(label="Après", queryset=Game.objects.none())

    def __init__(self, data: QueryDict | None, *, games: QuerySet[Game]) -> None:
        super().__init__(data, initial={"avant": games.first(), "apres": games.last()})
        for name in ("avant", "apres"):
            self.fields[name].queryset = games  # type: ignore[attr-defined]

    def clean(self) -> dict[str, object]:
        data = super().clean() or {}
        if data.get("avant") and data.get("avant") == data.get("apres"):
            raise forms.ValidationError("Choisissez deux parties différentes.")
        return data
