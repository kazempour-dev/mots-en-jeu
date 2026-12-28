"""Publish, correct, vote, comment and report."""

from collections.abc import Callable
from typing import Any

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.community import selectors
from apps.community.domain import rules
from apps.community.forms import (
    CommentForm,
    ResourceForm,
    RestoreForm,
    SeriousReportForm,
    make_question_form,
    question_initial,
    read_question,
    resource_initial,
)
from apps.community.models import RESOURCE, Comment, Content, Item, Proposal
from apps.community.services import moderation, writing
from apps.core.errors import BusinessError
from apps.core.permissions import current_user, signed_in_required
from apps.core.selectors import get_site_settings
from apps.questions.domain.drafts import Kind
from apps.questions.domain.guidance import GUIDANCE
from apps.questions.models import Collection, Question, QuestionType


@signed_in_required
@require_safe
def choose_type(request: HttpRequest) -> HttpResponse:
    return render(request, "community/choose_type.html")


@signed_in_required
@require_http_methods(["GET", "POST"])
def create(request: HttpRequest, kind: str) -> HttpResponse:
    user = current_user(request)
    if user.community_since is None:
        return redirect("community:join")
    copied = _find_own_question(request, kind)
    initial = question_initial(copied) if copied else None
    form, read = _make_form(request, kind, initial=initial)
    if form.is_valid():
        try:
            item = writing.publish(read(), author=user)
        except BusinessError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, "C'est publié. Merci pour votre contribution !")
            return redirect("community:item", item.pk)
    context = _form_context(form, kind) | {"is_new": True, "title": "Nouvelle contribution"}
    return render(request, "community/edit.html", context)


@signed_in_required
@require_http_methods(["GET", "POST"])
def change(request: HttpRequest, item_id: int) -> HttpResponse:
    """The author corrects at once. Everybody else proposes."""
    user = current_user(request)
    if user.community_since is None:
        return redirect("community:join")
    item = _find(request, item_id)
    is_direct = writing.may_change(item, user)
    start = _version_to_show(request, item)
    initial = question_initial(start) if start.is_question else resource_initial(start)
    form, read = _make_form(request, start.kind, initial=initial, is_change=True)
    if form.is_valid():
        save: Callable[..., Any] = writing.correct if is_direct else writing.propose
        try:
            save(item_id, read(), reason=form.cleaned_data["reason"], by=user)
        except BusinessError as error:
            form.add_error(None, str(error))
        else:
            done = "La nouvelle version est publiée." if is_direct else "Merci, c'est proposé."
            messages.success(request, done)
            return redirect("community:item", item_id)
    context = _form_context(form, start.kind) | {
        "item": item,
        "is_direct": is_direct,
        "title": "Modifier" if is_direct else "Proposer une correction",
        "votes_needed": rules.VOTES_TO_APPLY,
    }
    return render(request, "community/edit.html", context)


@signed_in_required
@require_http_methods(["GET", "POST"])
def restore(request: HttpRequest, item_id: int, number: int) -> HttpResponse:
    item = _find(request, item_id)
    version = get_object_or_404(item.versions, number=number)
    form = RestoreForm(request.POST or None)
    if form.is_valid():
        try:
            writing.restore(
                item_id, number, reason=form.cleaned_data["reason"], by=current_user(request)
            )
        except BusinessError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f"La version {number} est de nouveau visible.")
        return redirect("community:history", item_id)
    context = {"item": item, "version": version, "form": form}
    return render(request, "community/restore.html", context)


@signed_in_required
@require_POST
def decide(request: HttpRequest, proposal_id: int) -> HttpResponse:
    proposal = get_object_or_404(Proposal, pk=proposal_id)
    _find(request, proposal.item_id)
    actions = {
        "accept": writing.accept,
        "refuse": writing.refuse,
        "withdraw": writing.withdraw,
        "vote": writing.vote,
    }
    action = next((name for name in actions if name in request.POST), None)
    if action is None:
        raise Http404
    try:
        proposal = actions[action](proposal_id, by=current_user(request))
    except BusinessError as error:
        messages.error(request, str(error))
    else:
        done = {
            Proposal.Status.OPEN: "Votre vote est compté.",
            Proposal.Status.APPLIED: "La correction est appliquée.",
            Proposal.Status.REFUSED: "La correction est refusée.",
            Proposal.Status.WITHDRAWN: "Votre proposition est retirée.",
        }
        messages.success(request, done[Proposal.Status(proposal.status)])
    return redirect("community:item", proposal.item_id)


@signed_in_required
@require_POST
def comment(request: HttpRequest, item_id: int) -> HttpResponse:
    form = CommentForm(request.POST)
    if not form.is_valid():
        messages.error(request, f"Écrivez de 1 à {rules.MAX_COMMENT} caractères.")
        return redirect("community:item", item_id)
    data = form.cleaned_data
    try:
        moderation.write_comment(
            item_id, data["text"], by=current_user(request), objection=data["objection"]
        )
    except BusinessError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "C'est publié sous la contribution.")
    return redirect("community:item", item_id)


@signed_in_required
@require_http_methods(["GET", "POST"])
def report_item(request: HttpRequest, item_id: int) -> HttpResponse:
    return _report(request, _find(request, item_id), item_id)


@signed_in_required
@require_http_methods(["GET", "POST"])
def report_comment(request: HttpRequest, comment_id: int) -> HttpResponse:
    target = get_object_or_404(Comment, pk=comment_id, hidden_at=None)
    _find(request, target.item_id)
    return _report(request, target, target.item_id)


def _report(request: HttpRequest, target: Item | Comment, item_id: int) -> HttpResponse:
    user = current_user(request)
    if user.community_since is None:
        return redirect("community:join")
    form = SeriousReportForm(request.POST or None)
    if form.is_valid():
        try:
            moderation.report_serious(target, **form.cleaned_data, by=user)
        except BusinessError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, "Merci. Un administrateur va regarder ce contenu.")
            return redirect("community:list")
    return render(request, "community/report.html", {"form": form, "target": target})


def _make_form(
    request: HttpRequest, kind: str, *, initial: dict[str, Any] | None, is_change: bool = False
) -> tuple[Any, Callable[[], writing.Writing]]:
    """Return the form, and what turns it into a contribution once it is valid."""
    data = request.POST if request.method == "POST" else None
    if kind == RESOURCE:
        resource = ResourceForm(
            data,
            initial=initial or {},
            allowed_sites=get_site_settings().allowed_sites.split(),
            is_change=is_change,
        )
        return resource, resource.read
    if kind not in QuestionType.values:
        raise Http404
    question = make_question_form(
        Kind(kind), data, user=current_user(request), initial=initial, is_change=is_change
    )
    return question, lambda: read_question(question)


def _form_context(form: Any, kind: str) -> dict[str, Any]:
    is_question = kind != RESOURCE
    return {
        "form": form,
        "kind": kind,
        "type_label": QuestionType(kind).label if is_question else "Ressource",
        "guidance": GUIDANCE[Kind(kind)] if is_question else None,
    }


def _find_own_question(request: HttpRequest, kind: str) -> Question | None:
    """« Publier une copie » starts from a private question of the same teacher."""
    number = request.GET.get("question", "")
    if not number.isdecimal() or len(number) > 9:
        return None
    own = Question.objects.filter(owner=current_user(request), collection=Collection.TEACHER)
    return own.filter(pk=int(number), type=kind).first()


def _version_to_show(request: HttpRequest, item: Item) -> Content:
    """« Reprendre cette version » in the history fills the form with it."""
    number = request.GET.get("version", "")
    if number.isdecimal() and len(number) < 5:
        return get_object_or_404(item.versions, number=int(number)).content
    return item.content


def _find(request: HttpRequest, item_id: int) -> Item:
    return get_object_or_404(selectors.visible_items(current_user(request)), pk=item_id)
