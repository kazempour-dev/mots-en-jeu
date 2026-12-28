from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.classrooms.forms import ClassroomForm
from apps.classrooms.selectors import visible_classrooms
from apps.core.permissions import current_user, teacher_required


@teacher_required
@require_http_methods(["GET", "POST"])
def classroom_list(request: HttpRequest) -> HttpResponse:
    user = current_user(request)
    form = ClassroomForm(request.POST or None, teacher=user)
    if form.is_valid():
        form.save()
        messages.success(request, "La classe est créée.")
        return redirect("classrooms:list")
    context = {"form": form, "classrooms": visible_classrooms(user)}
    return render(request, "classrooms/list.html", context)


@teacher_required
@require_http_methods(["GET", "POST"])
def edit(request: HttpRequest, classroom_id: int) -> HttpResponse:
    classroom = get_object_or_404(visible_classrooms(current_user(request)), pk=classroom_id)
    title = str(classroom)
    form = ClassroomForm(request.POST or None, instance=classroom, teacher=classroom.teacher)
    if form.is_valid():
        form.save()
        messages.success(request, "La classe est enregistrée.")
        return redirect("classrooms:list")
    context = {"form": form, "classroom": classroom, "title": title}
    return render(request, "classrooms/edit.html", context)


@teacher_required
@require_http_methods(["GET", "POST"])
def delete(request: HttpRequest, classroom_id: int) -> HttpResponse:
    classroom = get_object_or_404(visible_classrooms(current_user(request)), pk=classroom_id)
    if request.method == "POST":
        classroom.delete()
        messages.success(request, "La classe est supprimée.")
        return redirect("classrooms:list")
    context = {
        "title": f"Supprimer la classe « {classroom} » ?",
        "text": "Le rapport de la classe disparaît. "
        "Ses parties et leurs rapports sont conservés, sans classe.",
        "action": "Supprimer la classe",
        "back_url": reverse("classrooms:edit", args=[classroom_id]),
    }
    return render(request, "components/confirm.html", context)
