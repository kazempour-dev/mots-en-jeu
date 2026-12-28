from django.urls import path

from apps.quizzes import views

app_name = "quizzes"

urlpatterns = [
    path("quiz/", views.quiz_list, name="list"),
    path("quiz/nouveau/", views.new, name="new"),
    path("quiz/nouveau/questions/", views.review_draft, name="review_draft"),
    path("quiz/nouveau/choisir/", views.new_by_hand, name="new_by_hand"),
    path("quiz/<int:quiz_id>/", views.quiz_detail, name="detail"),
    path("quiz/<int:quiz_id>/titre/", views.rename, name="rename"),
    path("quiz/<int:quiz_id>/ajouter/", views.add_questions, name="add_questions"),
    path("quiz/<int:quiz_id>/questions/<int:item_id>/", views.change_item, name="change_item"),
    path("quiz/<int:quiz_id>/partager/", views.share, name="share"),
    path("quiz/<int:quiz_id>/copier/", views.copy, name="copy"),
    path("quiz/<int:quiz_id>/supprimer/", views.delete, name="delete"),
]
