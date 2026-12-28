from django.urls import path

from apps.practice import views

app_name = "practice"

urlpatterns = [
    path("entrainement/", views.choose, name="choose"),
    path("entrainement/question/", views.question, name="question"),
    path("entrainement/suite/", views.go_on, name="go_on"),
    path("entrainement/bilan/", views.summary, name="summary"),
    path("entrainement/erreurs/", views.retry, name="retry"),
    path("entrainement/signaler/", views.report, name="report"),
]
