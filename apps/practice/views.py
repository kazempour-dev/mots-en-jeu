"""Free practice: no account, no timer, no ranking, nothing saved in the database."""

import random
import secrets
from dataclasses import asdict
from typing import Any

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.core.forms import draw_count
from apps.core.question_count import PRACTICE_SECONDS, describe_lowering
from apps.core.ratelimit import RateLimit, client_address, is_exceeded, record_attempt, take_turn
from apps.core.selectors import practice_limits
from apps.practice.domain.run import Run, read_answer
from apps.practice.forms import StartForm
from apps.practice.selectors import (
    count_questions,
    describe_result,
    draw_questions,
    find_question,
    results_by_topic,
)
from apps.questions.domain.cards import LEVEL_CARDS
from apps.questions.domain.drafts import Kind
from apps.questions.domain.full_sentence import complete
from apps.questions.domain.word_order import shuffle_words
from apps.questions.forms import PupilErrorReportForm
from apps.questions.models import Level, Question
from apps.questions.selectors import TopicTile, list_topic_tiles, offered_levels
from apps.questions.services.questions import report_error

SESSION_KEY = "practice"
# A whole school may share one address.
# Each answer shows a solution. These limits are far above what a class does, and slow down
# somebody who copies the whole bank.
ANSWERS_PER_BROWSER = RateLimit("practice-answers", 150, 60 * 60)
ANSWERS_PER_ADDRESS = RateLimit("practice-answers-address", 2000, 60 * 60)
REPORTS_PER_ADDRESS = RateLimit("practice-report", 100, 10 * 60)


@login_not_required
@require_http_methods(["GET", "POST"])
def choose(request: HttpRequest) -> HttpResponse:
    data = request.POST if request.method == "POST" else request.GET
    level = data.get("niveau", "")
    if level not in Level.values:
        return render(request, "practice/choose_level.html", {"levels": offered_levels()})
    # A link such as the one at the end of a game may name a topic.
    form = StartForm(request.POST or None, level=level, initial={"topic": data.get("theme")})
    if form.is_valid():
        count = form.cleaned_data["count"]
        topic = form.cleaned_data["topic"]
        topics = [topic] if topic else form.cleaned_data["mix"]
        questions = draw_questions(level, topics, count)
        limits = practice_limits()
        if limits.refuses(count, count_questions(level, topics)):
            form.add_error("count", limits.sentence)
        elif questions:
            if len(questions) < count:
                messages.info(request, describe_lowering(len(questions)))
            return _start(request, Run(level=level, questions=questions))
    groups = list_topic_tiles([level])
    total = sum(tile.count for _, tiles in groups for tile in tiles)
    chosen = _chosen_topic(form, groups)
    available = next((t.count for _, tiles in groups for t in tiles if t.pk == chosen), total)
    context = {
        "form": form,
        "level": next(card for card in LEVEL_CARDS if card.level == level),
        "groups": groups,
        "total": total,
        "chosen": chosen,
        "choice": draw_count(form, "count", available=available, seconds=PRACTICE_SECONDS),
    }
    return render(request, "practice/choose.html", context)


@login_not_required
@require_http_methods(["GET", "POST"])
def question(request: HttpRequest) -> HttpResponse:
    run = _load(request)
    if run is None:
        return _expired(request)
    current = _current_question(run)
    if current is None:
        _save(request, run)
        return redirect("practice:summary")
    draft = current.to_draft()
    # The words change only if the question was corrected in the meantime.
    if draft.kind is Kind.ORDRE and sorted(run.words) != sorted(draft.answers):
        run.words = shuffle_words(draft.answers, random.shuffle)
    error = ""
    if request.method == "POST" and _is_for(request, run) and not run.is_answered:
        given = read_answer(request.POST.get("answer", ""), draft, run.words)
        if given:
            browser = request.session.session_key or ""
            address = client_address(request)
            within = take_turn(ANSWERS_PER_BROWSER, browser)
            if not take_turn(ANSWERS_PER_ADDRESS, address) or not within:
                return render(request, "practice/pause.html", status=429)
            run.save_answer(given)
        else:
            error = "Place tous les mots." if draft.kind is Kind.ORDRE else "Donne une réponse."
    _save(request, run)
    if request.method == "POST" and not error:
        return redirect("practice:question")
    context = {
        "run": run,
        "question": current,
        "draft": draft,
        "error": error,
        "sentence": complete(draft, run.answer) if run.is_answered else None,
        "quality": run.qualities[run.current] if run.is_answered else None,
        "form": PupilErrorReportForm(),
    }
    return render(request, "practice/question.html", context)


@login_not_required
@require_POST
def go_on(request: HttpRequest) -> HttpResponse:
    run = _load(request)
    if run is None:
        return _expired(request)
    if _is_for(request, run) and run.is_answered:
        run.go_on()
        _save(request, run)
    return redirect("practice:summary" if run.is_finished else "practice:question")


@login_not_required
@require_POST
def finish(request: HttpRequest) -> HttpResponse:
    """« Terminer maintenant »: a result for the questions already answered."""
    run = _load(request)
    if run is None:
        return _expired(request)
    if not run.qualities:
        return redirect("practice:question")
    run.stop()
    _save(request, run)
    return redirect("practice:summary")


@login_not_required
@require_safe
def summary(request: HttpRequest) -> HttpResponse:
    run = _load(request)
    if run is None:
        return _expired(request)
    if not run.is_finished:
        return redirect("practice:question")
    results = results_by_topic(run.questions, run.qualities)
    context = {
        "run": run,
        "card": describe_result(run, results),
        "right": run.qualities.count(1),
        "almost": run.qualities.count(0.5),
        "wrong": run.qualities.count(0),
        "results": results,
    }
    return render(request, "practice/summary.html", context)


@login_not_required
@require_POST
def retry(request: HttpRequest) -> HttpResponse:
    run = _load(request)
    if run is None or not run.is_finished or not run.mistakes:
        return _expired(request)
    return _start(request, Run(level=run.level, questions=run.mistakes))


@login_not_required
@require_POST
def report(request: HttpRequest) -> HttpResponse:
    run = _load(request)
    if run is None or not run.is_answered:
        return _expired(request)
    current = _current_question(run)
    form = PupilErrorReportForm(request.POST)
    address = client_address(request)
    if current is None or not form.is_valid():
        messages.error(
            request, "Le signalement n'est pas parti. Raccourcis ton commentaire, puis réessaie."
        )
    elif is_exceeded(REPORTS_PER_ADDRESS, address):
        messages.error(request, "Trop de signalements. Réessaie plus tard.")
    else:
        record_attempt(REPORTS_PER_ADDRESS, address)
        report_error(current, form.cleaned_data["comment"])
        messages.success(request, "Merci, c'est signalé.")
    return redirect("practice:question")


def _chosen_topic(form: StartForm, groups: list[tuple[str, list[TopicTile]]]) -> int | None:
    """An old link may name a topic that has nothing left: « Tous les thèmes » is then chosen."""
    value = str(form["topic"].value() or "")
    return next((t.pk for _, tiles in groups for t in tiles if str(t.pk) == value), None)


def _start(request: HttpRequest, run: Run) -> HttpResponse:
    run.mark = secrets.token_hex(4)
    _save(request, run)
    return redirect("practice:question")


def _load(request: HttpRequest) -> Run | None:
    saved: dict[str, Any] | None = request.session.get(SESSION_KEY)
    return Run(**saved) if saved else None


def _save(request: HttpRequest, run: Run) -> None:
    request.session[SESSION_KEY] = asdict(run)


def _expired(request: HttpRequest) -> HttpResponse:
    messages.info(request, "Choisis un entraînement pour commencer.")
    return redirect("practice:choose")


def _current_question(run: Run) -> Question | None:
    while not run.is_finished:
        if found := find_question(run.questions[run.current]):
            return found
        run.drop_current()
    return None


def _is_for(request: HttpRequest, run: Run) -> bool:
    """A form sent twice, or from an old tab, is about another question."""
    return request.POST.get("number") == str(run.number)
