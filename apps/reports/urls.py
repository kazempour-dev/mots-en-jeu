from django.urls import path

from apps.reports import views

app_name = "reports"

urlpatterns = [
    path("parties/<uuid:game_id>/rapport/", views.game_report, name="game"),
    path("parties/<uuid:game_id>/revision/", views.review_game, name="review_game"),
    path("parties/<uuid:game_id>/classe/", views.change_classroom, name="change_classroom"),
    path(
        "parties/<uuid:game_id>/questions.csv", views.export_game_questions, name="game_questions"
    ),
    path("parties/<uuid:game_id>/joueurs.csv", views.export_game_players, name="game_players"),
    path("classes/<int:classroom_id>/", views.classroom_report, name="classroom"),
    path("classes/<int:classroom_id>/revision/", views.review_classroom, name="review_classroom"),
    path("classes/<int:classroom_id>/questions.csv", views.export_classroom, name="classroom_csv"),
]
