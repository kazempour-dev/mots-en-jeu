from django.urls import path

from apps.practice import views, views_lessons

app_name = "practice"

urlpatterns = [
    path("apprendre/", views_lessons.lesson_list, name="lessons"),
    path("apprendre/<slug:level>/", views_lessons.level_lessons, name="level_lessons"),
    path("apprendre/<slug:level>/<slug:slug>/", views_lessons.lesson, name="lesson"),
    path("entrainement/", views.choose, name="choose"),
    path("entrainement/question/", views.question, name="question"),
    path("entrainement/suite/", views.go_on, name="go_on"),
    path("entrainement/terminer/", views.finish, name="finish"),
    path("entrainement/bilan/", views.summary, name="summary"),
    path("entrainement/erreurs/", views.retry, name="retry"),
    path("entrainement/signaler/", views.report, name="report"),
]
