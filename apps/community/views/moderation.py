"""The decisions of administrators."""

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.accounts.models import User
from apps.accounts.services import may_manage
from apps.community import selectors
from apps.community.models import Comment, Item
from apps.community.services import moderation as services
from apps.core.errors import BusinessError
from apps.core.permissions import admin_required, current_user


@admin_required
@require_safe
def overview(request: HttpRequest) -> HttpResponse:
    context = {
        "items": selectors.items_to_moderate(),
        "comments": selectors.comments_to_moderate(),
        "objections": selectors.open_rights_objections(),
    }
    return render(request, "community/moderation.html", context)


@admin_required
@require_POST
def decide_item(request: HttpRequest, item_id: int) -> HttpResponse:
    return _decide(request, get_object_or_404(Item, pk=item_id))


@admin_required
@require_POST
def decide_comment(request: HttpRequest, comment_id: int) -> HttpResponse:
    return _decide(request, get_object_or_404(Comment, pk=comment_id))


@admin_required
@require_POST
def close_objection(request: HttpRequest, comment_id: int) -> HttpResponse:
    objection = get_object_or_404(Comment, pk=comment_id)
    services.close_objection(comment_id, by=current_user(request))
    messages.success(request, "L'objection est fermée.")
    return redirect("community:item", objection.item_id)


@admin_required
@require_http_methods(["GET", "POST"])
def hide_account(request: HttpRequest, user_id: int) -> HttpResponse:
    author = get_object_or_404(User, pk=user_id)
    if not may_manage(current_user(request), author):
        raise Http404
    if request.method == "POST":
        try:
            count = services.hide_everything(author, by=current_user(request))
        except BusinessError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f"Contenus masqués : {count}.")
        return redirect("community:moderation")
    context = {
        "title": f"Masquer tout ce que {author.community_name} a publié ?",
        "text": "Ses questions, ses ressources et ses commentaires ne seront plus visibles. "
        "Pour l'empêcher de se connecter, désactivez aussi son compte dans « Utilisateurs ».",
        "action": "Tout masquer",
        "back_url": reverse("community:moderation"),
    }
    return render(request, "components/confirm.html", context)


def _decide(request: HttpRequest, target: Item | Comment) -> HttpResponse:
    user = current_user(request)
    if "hide" in request.POST:
        services.hide(target, by=user)
        messages.success(request, "Le contenu est masqué.")
    elif "show" in request.POST:
        services.show(target, by=user)
        messages.success(request, "Le contenu est visible.")
    return redirect("community:moderation")
