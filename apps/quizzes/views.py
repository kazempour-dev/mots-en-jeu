from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.core.errors import BusinessError
from apps.core.permissions import current_user, teacher_required
from apps.core.ratelimit import RateLimit, take_turn
from apps.questions.selectors import playable_questions, search_questions
from apps.quizzes import selectors, services
from apps.quizzes.forms import AddQuestionsFilterForm, QuizForm, ShareForm
from apps.quizzes.models import Quiz

PAGE_SIZE = 20
SEARCHES_PER_TEACHER = RateLimit("question-search", 300, 60 * 60)


@teacher_required
@require_http_methods(["GET", "POST"])
def quiz_list(request: HttpRequest) -> HttpResponse:
    user = current_user(request)
    form = QuizForm(request.POST or None)
    if form.is_valid():
        quiz = services.create_quiz(title=form.cleaned_data["title"], owner=user)
        return redirect("quizzes:add_questions", quiz.pk)
    quizzes = selectors.with_question_count(selectors.visible_quizzes(user))
    context = {
        "form": form,
        "own": quizzes.filter(owner=user),
        "others": quizzes.exclude(owner=user),
    }
    return render(request, "quizzes/list.html", context)


@teacher_required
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


@teacher_required
@require_POST
def rename(request: HttpRequest, quiz_id: int) -> HttpResponse:
    quiz = _get_editable(request, quiz_id)
    form = QuizForm(request.POST)
    if form.is_valid():
        services.rename_quiz(quiz, form.cleaned_data["title"])
        messages.success(request, "Le titre est enregistré.")
    else:
        messages.error(request, "Le titre doit avoir de 1 à 100 caractères.")
    return redirect("quizzes:detail", quiz_id)


@teacher_required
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


@teacher_required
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


@teacher_required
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


@teacher_required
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


def _get_editable(request: HttpRequest, quiz_id: int) -> Quiz:
    return get_object_or_404(selectors.editable_quizzes(current_user(request)), pk=quiz_id)
