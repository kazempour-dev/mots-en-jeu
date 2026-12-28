"""Topics and sources, managed by administrators, and the public page of credits."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.db.models import Model, QuerySet
from django.forms import ModelForm
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_safe

from apps.core.errors import BusinessError
from apps.core.permissions import admin_required
from apps.questions import selectors
from apps.questions.forms import SourceForm, TopicForm
from apps.questions.models import Source, Topic
from apps.questions.services.questions import delete_source, delete_topic


@dataclass(frozen=True)
class Reference:
    """What differs between the pages of topics and the pages of sources."""

    model: type[Model]
    form: type[ModelForm]
    list_items: Callable[[], QuerySet[Any]]
    delete: Callable[[Any], None]
    title: str
    new_title: str
    help_text: str


REFERENCES = {
    "themes": Reference(
        model=Topic,
        form=TopicForm,
        list_items=selectors.list_topics,
        delete=delete_topic,
        title="Thèmes",
        new_title="Nouveau thème",
        help_text="Un fichier CSV doit utiliser exactement ces noms.",
    ),
    "sources": Reference(
        model=Source,
        form=SourceForm,
        list_items=selectors.list_sources,
        delete=delete_source,
        title="Sources",
        new_title="Nouvelle source",
        help_text="Chaque question indique d'où elle vient et sous quelle licence.",
    ),
}


@admin_required
@require_http_methods(["GET", "POST"])
def reference_list(request: HttpRequest, slug: str) -> HttpResponse:
    reference = REFERENCES[slug]
    form = reference.form(request.POST or None)
    if form.is_valid():
        form.save()
        messages.success(request, "C'est enregistré.")
        return redirect("questions:references", slug)
    context = {"reference": reference, "slug": slug, "form": form, "items": reference.list_items()}
    return render(request, "questions/references.html", context)


@admin_required
@require_http_methods(["GET", "POST"])
def reference_edit(request: HttpRequest, slug: str, item_id: int) -> HttpResponse:
    reference = REFERENCES[slug]
    item = get_object_or_404(reference.model, pk=item_id)
    title = str(item)
    form = reference.form(request.POST or None, instance=item)
    if form.is_valid():
        form.save()
        messages.success(request, "C'est enregistré.")
        return redirect("questions:references", slug)
    context = {"reference": reference, "slug": slug, "form": form, "title": title}
    return render(request, "questions/reference_edit.html", context)


@admin_required
@require_http_methods(["GET", "POST"])
def reference_delete(request: HttpRequest, slug: str, item_id: int) -> HttpResponse:
    reference = REFERENCES[slug]
    item = get_object_or_404(reference.model, pk=item_id)
    if request.method == "POST":
        try:
            reference.delete(item)
        except BusinessError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "C'est supprimé.")
        return redirect("questions:references", slug)
    context = {
        "title": f"Supprimer « {item} » ?",
        "text": "Cette action est définitive.",
        "action": "Supprimer",
        "back_url": reverse("questions:references", args=[slug]),
    }
    return render(request, "components/confirm.html", context)


@login_not_required
@require_safe
def credits_page(request: HttpRequest) -> HttpResponse:
    context = {
        "sources": selectors.list_published_sources(),
        "photos": selectors.list_credited_photos(),
        "external_credits": selectors.list_external_credits(),
    }
    return render(request, "questions/credits.html", context)
