from django.urls import path

from apps.games.views import safety, student, teacher

app_name = "games"

urlpatterns = [
    path("rejoindre/", student.enter_pin, name="enter_pin"),
    path("rejoindre/<str:pin>/", student.join, name="join"),
    path("jeu/<uuid:game_id>/", student.play, name="play"),
    path("jeu/<uuid:game_id>/signaler/", student.report, name="report"),
    path("jeu/<uuid:game_id>/signaler-partie/", safety.report_game, name="report_game"),
    path("administration/parties/", safety.moderation, name="moderation"),
    path("administration/parties/membres/", safety.switch_member_games, name="switch_member_games"),
    path("administration/parties/<uuid:game_id>/arreter/", safety.stop, name="stop"),
    path(
        "administration/parties/<uuid:game_id>/classer/", safety.close_reports, name="close_reports"
    ),
    path("parties/", teacher.game_list, name="list"),
    path("parties/affiche/", teacher.poster, name="poster"),
    path("parties/affiche/qr.svg", teacher.poster_qr_code, name="poster_qr_code"),
    path("parties/sons/", teacher.listen, name="sounds"),
    path("parties/<uuid:game_id>/certificat/", teacher.certificate, name="certificate"),
    path("parties/<uuid:game_id>/", teacher.host, name="host"),
    path("parties/<uuid:game_id>/qr.svg", teacher.qr_code, name="qr_code"),
    path("parties/<uuid:game_id>/essai/", teacher.test_screens, name="test"),
    path("quiz/<int:quiz_id>/tester/", teacher.try_quiz, name="try"),
    path("quiz/<int:quiz_id>/lancer/", teacher.launch, name="launch"),
]
