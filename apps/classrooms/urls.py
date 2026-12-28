from django.urls import path

from apps.classrooms import views

app_name = "classrooms"

urlpatterns = [
    path("classes/", views.classroom_list, name="list"),
    path("classes/<int:classroom_id>/modifier/", views.edit, name="edit"),
    path("classes/<int:classroom_id>/supprimer/", views.delete, name="delete"),
]
