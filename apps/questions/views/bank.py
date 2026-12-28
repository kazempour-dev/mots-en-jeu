from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404, HttpRequest, HttpResponse, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.core.errors import BusinessError
from apps.core.permissions import current_user
from apps.questions.forms import (
    QUESTION_FORMS,
    ErrorReportForm,
    ImageForm,
    QuestionFilterForm,
    QuestionForm,
)
from apps.questions.models import ErrorReport, MediaFile, Question, QuestionType, Status
from apps.questions.selectors import list_open_reports, questions_with_content, search_questions
from apps.questions.services import questions as services
from apps.questions.services.media import add_media, free_name

PAGE_SIZE = 50


@require_safe
def question_list(request: HttpRequest) -> HttpResponse:
    form = QuestionFilterForm(request.GET)
    questions = search_questions(form.filters())
    page = Paginator(questions, PAGE_SIZE).get_page(request.GET.get("page"))
    context = {
        "form": form,
        "page": page,
        "is_filtered": any(value for name, value in request.GET.items() if name != "page"),
    }
    return render(request, "questions/list.html", context)


@require_safe
def question_detail(request: HttpRequest, question_id: int) -> HttpResponse:
    question = get_object_or_404(questions_with_content(), pk=question_id)
    context = {
        "question": question,
        "draft": question.to_draft(),
        "pictures": question.pictures,
        "reports": question.error_reports.filter(closed_at=None),
        "report_form": ErrorReportForm(),
    }
    return render(request, "questions/detail.html", context)


@require_safe
def choose_type(request: HttpRequest) -> HttpResponse:
    return render(request, "questions/choose_type.html")


@require_http_methods(["GET", "POST"])
def create_question(request: HttpRequest, question_type: str) -> HttpResponse:
    if question_type not in QUESTION_FORMS:
        raise Http404
    return _edit(request, Question(type=question_type))


@require_http_methods(["GET", "POST"])
def edit_question(request: HttpRequest, question_id: int) -> HttpResponse:
    return _edit(request, get_object_or_404(questions_with_content(), pk=question_id))


def _edit(request: HttpRequest, question: Question) -> HttpResponse:
    is_new = question.pk is None
    data = request.POST.copy() if request.method == "POST" else None
    upload, is_refused = _receive_image(request, data)
    form: QuestionForm = QUESTION_FORMS[question.type](data, instance=question)
    preview = None
    if form.is_valid() and form.draft and not is_refused:
        if "preview" not in request.POST:
            services.save_question(
                question,
                form.draft,
                pictures=form.pictures,
                editor=current_user(request),
                publish="publish" in request.POST,
            )
            messages.success(request, "La question est enregistrée.")
            return redirect("questions:detail", question.pk)
        preview = form.draft
    context = {
        "form": form,
        "upload": upload,
        "is_upload_refused": is_refused,
        "question": question,
        "preview": preview,
        "pictures": form.pictures if preview else [],
        "is_new": is_new,
        "type_label": QuestionType(question.type).label,
        "reports": [] if is_new else question.error_reports.filter(closed_at=None),
    }
    return render(request, "questions/edit.html", context)


def _receive_image(request: HttpRequest, data: QueryDict | None) -> tuple[ImageForm, bool]:
    """Add the image sent with a question to the library, and choose it in the question.

    This happens before the question is checked, so the file is not lost on a mistake elsewhere.
    Return the form for the next image, or the refused one and True.
    """
    name = "nouvelle"
    if data is None or f"{name}-file" not in request.FILES:
        return ImageForm(prefix=name), False
    upload = ImageForm(request.POST, request.FILES, prefix=name)
    if not upload.is_valid():
        return upload, True
    file = upload.cleaned_data.pop("file")
    try:
        media = add_media(
            file,
            kind=MediaFile.Kind.IMAGE,
            name=free_name(file.name),
            user=current_user(request),
            **upload.cleaned_data,
        )
    except BusinessError as error:
        upload.add_error("file", str(error))
        return upload, True
    data["image"] = str(media.pk)
    return ImageForm(prefix=name), False


@require_POST
def change_status(request: HttpRequest) -> HttpResponse:
    """Publish, archive or restore one or several questions."""
    editor = current_user(request)
    ids = [int(value) for value in request.POST.getlist("question") if value.isdecimal()]
    if not ids:
        messages.error(request, "Choisissez au moins une question.")
    elif "publish" in request.POST:
        result = services.publish_questions(ids, editor=editor)
        if result.published or not result.refused:
            messages.success(request, f"Questions publiées : {result.published}.")
        if result.refused:
            messages.error(request, f"Questions incomplètes, non publiées : {result.refused}.")
    elif "archive" in request.POST:
        count = services.archive_questions(ids, editor=editor)
        messages.success(request, f"Questions archivées : {count}.")
    elif "restore" in request.POST:
        services.restore_question(ids[0], editor=editor)
        messages.success(request, "La question est de nouveau « À vérifier ».")
    return redirect(_safe_next(request))


@require_POST
def report_error(request: HttpRequest, question_id: int) -> HttpResponse:
    question = get_object_or_404(Question.objects.exclude(status=Status.ARCHIVED), pk=question_id)
    form = ErrorReportForm(request.POST)
    if form.is_valid():
        services.report_error(question, form.cleaned_data["comment"])
        messages.success(request, "Merci, l'erreur est signalée.")
    else:
        messages.error(request, "Le commentaire est trop long.")
    return redirect("questions:detail", question_id)


@require_safe
def report_list(request: HttpRequest) -> HttpResponse:
    return render(request, "questions/reports.html", {"reports": list_open_reports()})


@require_POST
def dismiss_report(request: HttpRequest, report_id: int) -> HttpResponse:
    report = get_object_or_404(ErrorReport, pk=report_id)
    services.dismiss_report(report.pk, editor=current_user(request))
    messages.success(request, "Le signalement est classé.")
    return redirect("questions:reports")


def _safe_next(request: HttpRequest) -> str:
    """Return to the list with its filters, but never to another site."""
    target = request.POST.get("next", "")
    allowed = url_has_allowed_host_and_scheme(target, allowed_hosts=None)
    return target if allowed else reverse("questions:list")
