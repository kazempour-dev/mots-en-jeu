"""Read the community, practise with it, and add a question to a quiz."""

import random
from typing import Any

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.accounts.registration import join_community
from apps.community import selectors
from apps.community.domain import rules
from apps.community.domain.differences import FieldChange, compare_fields
from apps.community.forms import CommentForm, ItemFilterForm, JoinForm, QuizChoiceForm
from apps.community.models import Content, Item
from apps.community.services.access import may_vote
from apps.community.services.quizzes import add_to_quiz
from apps.community.services.writing import may_change
from apps.core.errors import BusinessError
from apps.core.permissions import current_user, signed_in_required, teacher_required
from apps.practice.domain.run import read_answer
from apps.questions.domain.drafts import Kind
from apps.questions.domain.word_order import shuffle_words
from apps.questions.models import Level

PAGE_SIZE = 20


@signed_in_required
@require_safe
def item_list(request: HttpRequest) -> HttpResponse:
    user = current_user(request)
    form = ItemFilterForm(request.GET)
    items = selectors.search_items(form.filters(), selectors.visible_items(user))
    return _render_list(request, items, title="Communauté", form=form)


@signed_in_required
@require_safe
def own_items(request: HttpRequest) -> HttpResponse:
    """Includes what was hidden, so that the author is not left without an explanation."""
    items = selectors.items_with_content().filter(author=current_user(request))
    return _render_list(request, items, title="Mes contributions", form=None)


def _render_list(
    request: HttpRequest, items: Any, *, title: str, form: ItemFilterForm | None
) -> HttpResponse:
    page = Paginator(items, PAGE_SIZE).get_page(request.GET.get("page"))
    context = {"page": page, "form": form, "title": title, "limit": rules.OBJECTIONS_TO_CONTEST}
    return render(request, "community/list.html", context)


@signed_in_required
@require_http_methods(["GET", "POST"])
def join(request: HttpRequest) -> HttpResponse:
    """For teachers: their account was opened without the rules of the community."""
    user = current_user(request)
    is_member = user.community_since is not None
    form = JoinForm(request.POST or None, user=user)
    if form.is_valid():
        try:
            join_community(user, form.cleaned_data["public_name"])
        except BusinessError as error:
            form.add_error("public_name", str(error))
        else:
            if is_member:
                messages.success(request, "Votre nom public est enregistré.")
                return redirect("accounts:profile")
            messages.success(request, "Bienvenue dans la communauté !")
            return redirect("community:list")
    return render(request, "community/join.html", {"form": form, "is_member": is_member})


@signed_in_required
@require_safe
def item(request: HttpRequest, item_id: int) -> HttpResponse:
    user = current_user(request)
    found = _find(request, item_id)
    content = found.content
    is_member = user.community_since is not None
    proposals = [
        {
            "proposal": proposal,
            "changes": compare(proposal.base.content, proposal.content),
            "votes": [vote.voter.community_name for vote in proposal.votes.all()],
            "is_own": proposal.author_id == user.pk,
            "can_vote": is_member
            and proposal.author_id != user.pk
            and all(vote.voter_id != user.pk for vote in proposal.votes.all()),
        }
        for proposal in selectors.open_proposals(found)
    ]
    context: dict[str, Any] = {
        "item": found,
        "content": content,
        "draft": content.to_draft() if content.is_question else None,
        "is_contested": rules.is_contested(found.objection_count),  # type: ignore[attr-defined]
        "comments": selectors.list_comments(found),
        "proposals": proposals,
        "votes_needed": rules.VOTES_TO_APPLY,
        "may_change": may_change(found, user),
        "may_vote": may_vote(user),
        "is_member": is_member,
        "comment_form": CommentForm(),
        "licence": rules.LICENCE,
    }
    if user.is_teacher and content.is_question and found.current and not found.hidden_at:
        context["quiz_form"] = QuizChoiceForm(
            teacher=user, initial={"number": found.current.number}
        )
    return render(request, "community/item.html", context)


@signed_in_required
@require_safe
def history(request: HttpRequest, item_id: int) -> HttpResponse:
    found = _find(request, item_id)
    versions = list(selectors.list_versions(found))
    former = [*versions[1:], None]
    rows = [
        {
            "version": version,
            "changes": compare(before.content, version.content) if before else [],
            "votes": [vote.voter.community_name for vote in version.proposal.votes.all()]
            if version.proposal
            else [],
        }
        for version, before in zip(versions, former, strict=True)
    ]
    context = {
        "item": found,
        "rows": rows,
        "may_change": may_change(found, current_user(request)),
    }
    return render(request, "community/history.html", context)


@signed_in_required
@require_safe
def practice(request: HttpRequest) -> HttpResponse:
    """One question of the community at a time, apart from the normal practice."""
    level = request.GET.get("niveau", "")
    if level in Level.values:
        ids = list(selectors.practice_items(level).values_list("pk", flat=True))
        last = request.GET.get("apres", "")
        others = [pk for pk in ids if str(pk) != last] or ids
        if others:
            return redirect("community:try", random.choice(others))  # noqa: S311
        messages.info(request, f"La communauté n'a pas encore de question de niveau {level}.")
    return render(request, "community/practice.html", {"levels": Level.values})


@signed_in_required
@require_http_methods(["GET", "POST"])
def try_item(request: HttpRequest, item_id: int) -> HttpResponse:
    found = _find(request, item_id)
    content = found.content
    if not content.is_question or rules.is_contested(
        found.objection_count  # type: ignore[attr-defined]
    ):
        return redirect("community:item", item_id)
    draft = content.to_draft()
    words = []
    if draft.kind is Kind.ORDRE:
        # The same order when the answer comes back, without keeping anything.
        words = shuffle_words(draft.answers, random.Random(content.pk).shuffle)  # noqa: S311
    context: dict[str, Any] = {
        "item": found,
        "content": content,
        "draft": draft,
        "words": words,
        "pictures": content.picture_choices,
    }
    if request.method == "POST":
        given = read_answer(request.POST.get("answer", ""), draft, words)
        if given:
            context["given"] = given
            context["quality"] = float(given.quality)
        else:
            context["error"] = (
                "Place tous les mots." if draft.kind is Kind.ORDRE else "Donne une réponse."
            )
    return render(request, "community/try.html", context)


@teacher_required
@require_POST
def use_in_quiz(request: HttpRequest, item_id: int) -> HttpResponse:
    teacher = current_user(request)
    form = QuizChoiceForm(request.POST, teacher=teacher)
    if not form.is_valid():
        messages.error(request, "Choisissez un quiz.")
        return redirect("community:item", item_id)
    quiz = form.cleaned_data["quiz"]
    try:
        add_to_quiz(item_id, number=form.cleaned_data["number"], quiz=quiz, teacher=teacher)
    except BusinessError as error:
        messages.error(request, str(error))
        return redirect("community:item", item_id)
    messages.success(
        request, f"La question est dans « {quiz} ». Elle restera telle que vous la voyez ici."
    )
    return redirect("community:item", item_id)


def compare(before: Content, after: Content) -> list[FieldChange]:
    return compare_fields(before.to_fields(), after.to_fields())


def _find(request: HttpRequest, item_id: int) -> Item:
    return get_object_or_404(selectors.visible_items(current_user(request)), pk=item_id)
