from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.core.errors import BusinessError
from apps.core.permissions import current_user, teacher_required
from apps.questions.forms import MediaForm
from apps.questions.selectors import deletable_media, list_media
from apps.questions.services.media import add_media, delete_media

PAGE_SIZE = 40
CREDIT_FIELDS = ("alternative_text", "author", "licence", "source_url")


@teacher_required
@require_http_methods(["GET", "POST"])
def media_list(request: HttpRequest) -> HttpResponse:
    form = MediaForm(request.POST or None, request.FILES or None)
    if form.is_valid():
        data = form.cleaned_data
        try:
            media = add_media(
                data["file"],
                kind=data["kind"],
                name=data["file"].name,
                user=current_user(request),
                **{name: data[name] for name in CREDIT_FIELDS},
            )
        except BusinessError as error:
            form.add_error("file", str(error))
        else:
            messages.success(request, f"Le fichier « {media.name} » est ajouté.")
            return redirect("questions:media")
    text = request.GET.get("nom", "").strip()
    page = Paginator(list_media(current_user(request), text), PAGE_SIZE).get_page(
        request.GET.get("page")
    )
    context = {"form": form, "page": page, "text": text}
    context["deletable"] = set(deletable_media(current_user(request)).values_list("pk", flat=True))
    return render(request, "questions/media.html", context)


@teacher_required
@require_http_methods(["GET", "POST"])
def media_delete(request: HttpRequest, media_id: int) -> HttpResponse:
    media = get_object_or_404(deletable_media(current_user(request)), pk=media_id)
    if request.method == "POST":
        try:
            delete_media(media, user=current_user(request))
        except BusinessError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "Le fichier est supprimé.")
        return redirect("questions:media")
    context = {
        "title": "Supprimer ce fichier ?",
        "text": f"« {media.name} » sera supprimé définitivement.",
        "action": "Supprimer le fichier",
        "back_url": reverse("questions:media"),
    }
    return render(request, "components/confirm.html", context)
