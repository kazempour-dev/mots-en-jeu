import random
from dataclasses import asdict
from typing import Any

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.core.errors import BusinessError
from apps.core.forms import draw_count
from apps.core.permissions import current_user, signed_in_required, teacher_required
from apps.core.question_count import GAME_SECONDS, describe_lowering
from apps.core.ratelimit import RateLimit, take_turn
from apps.core.selectors import quiz_limits
from apps.questions.domain.cards import LEVEL_CARDS
from apps.questions.domain.drawing import balanced_mix
from apps.questions.models import Level
from apps.questions.selectors import (
    list_candidates,
    list_topic_tiles,
    playable_questions,
    search_questions,
)
from apps.questions.views import bank
from apps.quizzes import selectors, services
from apps.quizzes.domain.mix import MAX_TITLE, QuizDraft, propose_title
from apps.quizzes.forms import AddQuestionsFilterForm, NewQuizForm, QuizForm, ShareForm
from apps.quizzes.models import Quiz

PAGE_SIZE = 20
DRAFT_KEY = "quiz-draft"
SEARCHES_PER_TEACHER = RateLimit("question-search", 300, 60 * 60)


@signed_in_required
@require_safe
def quiz_list(request: HttpRequest) -> HttpResponse:
    user = current_user(request)
    quizzes = selectors.with_question_count(selectors.visible_quizzes(user))
    context = {
        "own": quizzes.filter(owner=user),
        "others": quizzes.exclude(owner=user),
    }
    return render(request, "quizzes/list.html", context)


@signed_in_required
@require_http_methods(["GET", "POST"])
def new(request: HttpRequest) -> HttpResponse:
    """Choose levels and topics on cards. The site draws the questions."""
    draft = _load_draft(request)
    # « Changer le choix » comes back to the same cards.
    before = asdict(draft) if draft and "modifier" in request.GET else {}
    form = NewQuizForm(request.POST if request.method == "POST" else None, initial=before)
    if form.is_valid():
        count, levels = form.cleaned_data["count"], form.cleaned_data["levels"]
        topics = list(form.cleaned_data["topics"])
        candidates = list_candidates(levels, [topic.pk for topic in topics])
        questions = balanced_mix(candidates, count, random.shuffle)
        if not questions:
            form.add_error(None, "Il n'y a pas encore de question pour ce choix.")
        elif quiz_limits().refuses(count, len(candidates)):
            form.add_error("count", quiz_limits().sentence)
        elif not _may_see_answers(request, len(questions)):
            return render(request, "questions/too_many.html", status=429)
        else:
            if len(questions) < count:
                messages.info(request, describe_lowering(len(questions)))
            used = sorted({candidate.level for candidate in candidates})
            draft = QuizDraft(
                title=propose_title(used, [topic.name for topic in topics]),
                questions=questions,
                levels=levels,
                topics=[topic.pk for topic in topics],
                count=count,
                seen=list(questions),
            )
            _save_draft(request, draft)
            return redirect("quizzes:review_draft")
    chosen_levels = form["levels"].value() or []
    chosen_topics = {str(pk) for pk in form["topics"].value() or []}
    groups = list_topic_tiles(Level.values)
    available = sum(
        count
        for _, tiles in groups
        for tile in tiles
        for level, count in zip(tile.levels, tile.counts, strict=True)
        if (not chosen_levels or level in chosen_levels)
        and (not chosen_topics or str(tile.pk) in chosen_topics)
    )
    context = {
        "form": form,
        "levels": LEVEL_CARDS,
        "groups": groups,
        "chosen_levels": chosen_levels,
        "chosen_topics": chosen_topics,
        "choice": draw_count(form, "count", available=available, seconds=GAME_SECONDS),
    }
    return render(request, "quizzes/new.html", context)


@signed_in_required
@require_http_methods(["GET", "POST"])
def review_draft(request: HttpRequest) -> HttpResponse:
    """Every question with its answer, to replace, remove or move before saving."""
    draft = _load_draft(request)
    if draft is None:
        return redirect("quizzes:new")
    if request.method == "POST":
        return _change_draft(request, draft)
    questions = selectors.draft_questions(draft.questions)
    context = {
        "title": draft.title,
        "max_title": MAX_TITLE,
        "questions": [(question, question.to_draft()) for question in questions],
    }
    return render(request, "quizzes/review_draft.html", context)


@signed_in_required
@require_http_methods(["GET", "POST"])
def new_by_hand(request: HttpRequest) -> HttpResponse:
    """« Choisir moi-même »: a title first, then the search with its filters."""
    form = QuizForm(request.POST or None)
    if form.is_valid():
        title = form.cleaned_data["title"]
        quiz = services.create_quiz(title=title, owner=current_user(request))
        return redirect("quizzes:add_questions", quiz.pk)
    return render(request, "quizzes/new_by_hand.html", {"form": form})


@signed_in_required
@require_safe
def quiz_detail(request: HttpRequest, quiz_id: int) -> HttpResponse:
    user = current_user(request)
    quiz = get_object_or_404(selectors.visible_quizzes(user).select_related("owner"), pk=quiz_id)
    items = list(selectors.quiz_items(quiz))
    playable = set(playable_questions().filter(quiz_items__quiz=quiz).values_list("pk", flat=True))
    context = {
        "quiz": quiz,
        "items": [(item, item.question_id in playable) for item in items],
        "playable_count": len(playable),
        "can_edit": selectors.editable_quizzes(user).filter(pk=quiz.pk).exists(),
        "form": QuizForm(instance=quiz),
        "shared_with": quiz.shared_with.all(),
    }
    return render(request, "quizzes/detail.html", context)


@signed_in_required
@require_POST
def rename(request: HttpRequest, quiz_id: int) -> HttpResponse:
    quiz = _get_editable(request, quiz_id)
    form = QuizForm(request.POST)
    if form.is_valid():
        services.rename_quiz(quiz, form.cleaned_data["title"])
        messages.success(request, "Le titre est enregistré.")
    else:
        messages.error(request, str(form.errors["title"][0]))
    return redirect("quizzes:detail", quiz_id)


@signed_in_required
@require_http_methods(["GET", "POST"])
def add_questions(request: HttpRequest, quiz_id: int) -> HttpResponse:
    quiz = _get_editable(request, quiz_id)
    if request.method == "POST":
        ids = [int(value) for value in request.POST.getlist("question") if value.isdecimal()]
        try:
            count = services.add_questions(quiz, ids)
        except BusinessError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f"Questions ajoutées : {count}.")
        return redirect(request.get_full_path())
    if not take_turn(SEARCHES_PER_TEACHER, str(current_user(request).pk)):
        return render(request, "questions/too_many.html", status=429)
    form = AddQuestionsFilterForm(request.GET)
    # The answers stay on the server, so the search must not reveal them either.
    questions = search_questions(
        form.filters(), selectors.offered_questions(quiz), in_answers=False
    )
    page = Paginator(questions, PAGE_SIZE).get_page(request.GET.get("page"))
    context = {
        "quiz": quiz,
        "form": form,
        "page": page,
        "question_count": quiz.items.count(),
        "is_filtered": any(value for name, value in request.GET.items() if name != "page"),
    }
    return render(request, "quizzes/add_questions.html", context)


@signed_in_required
@require_POST
def change_item(request: HttpRequest, quiz_id: int, item_id: int) -> HttpResponse:
    quiz = _get_editable(request, quiz_id)
    if "remove" in request.POST:
        services.remove_question(quiz, item_id)
    elif "up" in request.POST or "down" in request.POST:
        services.move_question(quiz, item_id, up="up" in request.POST)
    return redirect(f"{reverse('quizzes:detail', args=[quiz_id])}#questions")


@teacher_required
@require_http_methods(["GET", "POST"])
def share(request: HttpRequest, quiz_id: int) -> HttpResponse:
    quiz = _get_editable(request, quiz_id)
    form = ShareForm(request.POST if request.method == "POST" else None, quiz=quiz)
    if form.is_valid():
        services.share_quiz(quiz, [teacher.pk for teacher in form.cleaned_data["teachers"]])
        messages.success(request, "Le partage est enregistré.")
        return redirect("quizzes:detail", quiz_id)
    return render(request, "quizzes/share.html", {"quiz": quiz, "form": form})


@signed_in_required
@require_POST
def copy(request: HttpRequest, quiz_id: int) -> HttpResponse:
    user = current_user(request)
    quiz = get_object_or_404(selectors.visible_quizzes(user), pk=quiz_id)
    duplicate = services.copy_quiz(quiz, owner=user)
    messages.success(request, "Voici votre copie. Vous pouvez la modifier librement.")
    if missing := quiz.items.count() - duplicate.items.count():
        messages.info(
            request,
            f"Questions privées ou de la communauté, non copiées : {missing}.",
        )
    return redirect("quizzes:detail", duplicate.pk)


@signed_in_required
@require_http_methods(["GET", "POST"])
def delete(request: HttpRequest, quiz_id: int) -> HttpResponse:
    quiz = _get_editable(request, quiz_id)
    if request.method == "POST":
        quiz.delete()
        messages.success(request, "Le quiz est supprimé.")
        return redirect("quizzes:list")
    context = {
        "title": f"Supprimer « {quiz} » ?",
        "text": "Le quiz est supprimé définitivement. "
        "Ses questions sont conservées et les parties déjà jouées sont conservées.",
        "action": "Supprimer le quiz",
        "back_url": reverse("quizzes:detail", args=[quiz_id]),
    }
    return render(request, "components/confirm.html", context)


def _change_draft(request: HttpRequest, draft: QuizDraft) -> HttpResponse:
    # The title is in the same form, so that no button makes the teacher lose it.
    draft.title = request.POST.get("title", "").strip()[:MAX_TITLE]
    if "save" in request.POST:
        return _keep_draft(request, draft)
    action, question = _read_action(request)
    anchor = question
    if action == "replace" and question in draft.questions:
        new_question = selectors.find_replacement(question, draft.seen)
        if new_question is None:
            messages.info(request, "Vous avez déjà vu toutes les questions de ce thème.")
        elif not _may_see_answers(request, 1):
            _save_draft(request, draft)
            return render(request, "questions/too_many.html", status=429)
        else:
            draft.replace(question, new_question)
            anchor = new_question
    elif action == "remove":
        draft.remove(question)
        anchor = 0
    elif action in ("up", "down"):
        draft.move(question, up=action == "up")
    _save_draft(request, draft)
    place = f"question-{anchor}" if anchor else "questions"
    return redirect(f"{reverse('quizzes:review_draft')}#{place}")


def _keep_draft(request: HttpRequest, draft: QuizDraft) -> HttpResponse:
    _save_draft(request, draft)
    if not draft.title:
        messages.error(request, "Donnez un titre au quiz.")
        return redirect("quizzes:review_draft")
    try:
        quiz = services.save_draft(
            title=draft.title, owner=current_user(request), question_ids=draft.questions
        )
    except BusinessError as error:
        messages.error(request, str(error))
        return redirect("quizzes:review_draft")
    del request.session[DRAFT_KEY]
    messages.success(request, "Le quiz est enregistré.")
    return redirect("quizzes:detail", quiz.pk)


def _read_action(request: HttpRequest) -> tuple[str, int]:
    """Each button carries the number of its question."""
    for action in ("replace", "remove", "up", "down"):
        value = request.POST.get(action, "")
        if value.isdecimal():
            return action, int(value)
    return "", 0


def _may_see_answers(request: HttpRequest, amount: int) -> bool:
    """The same daily limit as the pages of the questions, which show the answer too.

    Members see neither the text nor the answer, so nothing counts for them.
    """
    user = current_user(request)
    if user.is_admin or not user.is_teacher:
        return True
    return take_turn(bank.ANSWERS_PER_TEACHER, str(user.pk), amount)


def _load_draft(request: HttpRequest) -> QuizDraft | None:
    saved: dict[str, Any] | None = request.session.get(DRAFT_KEY)
    return QuizDraft(**saved) if saved else None


def _save_draft(request: HttpRequest, draft: QuizDraft) -> None:
    request.session[DRAFT_KEY] = asdict(draft)


def _get_editable(request: HttpRequest, quiz_id: int) -> Quiz:
    return get_object_or_404(selectors.editable_quizzes(current_user(request)), pk=quiz_id)
