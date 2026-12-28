from django.urls import path

from apps.community.views import moderation, reading, writing

app_name = "community"

urlpatterns = [
    path("communaute/", reading.item_list, name="list"),
    path("communaute/mes-contributions/", reading.own_items, name="own"),
    path("communaute/adhesion/", reading.join, name="join"),
    path("communaute/entrainement/", reading.practice, name="practice"),
    path("communaute/nouveau/", writing.choose_type, name="choose_type"),
    path("communaute/nouveau/<slug:kind>/", writing.create, name="create"),
    path("communaute/<int:item_id>/", reading.item, name="item"),
    path("communaute/<int:item_id>/essayer/", reading.try_item, name="try"),
    path("communaute/<int:item_id>/quiz/", reading.use_in_quiz, name="use_in_quiz"),
    path("communaute/<int:item_id>/historique/", reading.history, name="history"),
    path("communaute/<int:item_id>/modifier/", writing.change, name="change"),
    path(
        "communaute/<int:item_id>/versions/<int:number>/restaurer/",
        writing.restore,
        name="restore",
    ),
    path("communaute/<int:item_id>/commenter/", writing.comment, name="comment"),
    path("communaute/<int:item_id>/signaler/", writing.report_item, name="report_item"),
    path(
        "communaute/commentaires/<int:comment_id>/signaler/",
        writing.report_comment,
        name="report_comment",
    ),
    path("communaute/corrections/<int:proposal_id>/", writing.decide, name="decide"),
    path("communaute/moderation/", moderation.overview, name="moderation"),
    path(
        "communaute/moderation/contenus/<int:item_id>/",
        moderation.decide_item,
        name="decide_item",
    ),
    path(
        "communaute/moderation/commentaires/<int:comment_id>/",
        moderation.decide_comment,
        name="decide_comment",
    ),
    path(
        "communaute/moderation/objections/<int:comment_id>/fermer/",
        moderation.close_objection,
        name="close_objection",
    ),
    path(
        "communaute/moderation/comptes/<int:user_id>/masquer/",
        moderation.hide_account,
        name="hide_account",
    ),
]
