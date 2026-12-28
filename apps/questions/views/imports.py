from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.core.csv_files import csv_response, write_rows
from apps.core.errors import BusinessError
from apps.core.permissions import current_user, teacher_required
from apps.questions.domain import csv_file
from apps.questions.domain.csv_example import COLUMN_GROUPS, EXAMPLES
from apps.questions.forms import ImportForm
from apps.questions.models import ImportJob, Source, Topic
from apps.questions.services import imports as services

# Long lists are cut on screen. The downloaded file contains every rejected row.
MAX_SHOWN = 100


@teacher_required
@require_http_methods(["GET", "POST"])
def upload(request: HttpRequest) -> HttpResponse:
    form = ImportForm(request.POST or None, request.FILES or None)
    if form.is_valid():
        file = form.cleaned_data["file"]
        # Read one byte more than the limit: enough to refuse the file, never all of a huge one.
        data = file.read(csv_file.MAX_BYTES + 1)
        try:
            job = services.start_import(file_name=file.name, data=data, user=current_user(request))
        except BusinessError as error:
            form.add_error("file", str(error))
        else:
            return redirect("questions:import_detail", job.pk)
    context = {
        "form": form,
        "column_groups": COLUMN_GROUPS,
        "topics": Topic.objects.filter(is_active=True),
        "sources": Source.objects.order_by("name"),
    }
    return render(request, "questions/import_upload.html", context)


@teacher_required
@require_safe
def template(request: HttpRequest) -> HttpResponse:
    return csv_response(write_rows(csv_file.COLUMNS, EXAMPLES), "modele-questions.csv")


@teacher_required
@require_safe
def detail(request: HttpRequest, job_id: int) -> HttpResponse:
    """Show the preview, then the final summary."""
    job = _get_job(request, job_id)
    if job.status == ImportJob.Status.DONE:
        rejected = job.rejected_rows
        context = {"job": job, "rejected": rejected[:MAX_SHOWN], "rejected_count": len(rejected)}
        return render(request, "questions/import_done.html", context)
    if services.is_expired(job):
        return render(request, "questions/import_expired.html", status=410)
    analysis = services.analyse(job.content, job.user)
    context = {
        "job": job,
        "analysis": analysis,
        "valid": analysis.valid[:MAX_SHOWN],
        "errors": analysis.errors[:MAX_SHOWN],
        "duplicates": analysis.duplicates[:MAX_SHOWN],
        "max_shown": MAX_SHOWN,
    }
    return render(request, "questions/import_preview.html", context)


@teacher_required
@require_POST
def confirm(request: HttpRequest, job_id: int) -> HttpResponse:
    job = _get_job(request, job_id)
    try:
        services.confirm_import(
            job.pk, user=current_user(request), publish="publish" in request.POST
        )
    except BusinessError as error:
        messages.error(request, str(error))
    return redirect("questions:import_detail", job.pk)


@teacher_required
@require_safe
def rejected(request: HttpRequest, job_id: int) -> HttpResponse:
    rows = services.rejected_rows(_get_job(request, job_id))
    columns = (*csv_file.REPORT_COLUMNS, *csv_file.COLUMNS)
    return csv_response(write_rows(columns, rows), "lignes-refusees.csv")


def _get_job(request: HttpRequest, job_id: int) -> ImportJob:
    return get_object_or_404(ImportJob, pk=job_id, user=current_user(request))
