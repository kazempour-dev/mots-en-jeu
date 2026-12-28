from django.urls import path, re_path

from apps.questions.views import bank, imports, library, references

app_name = "questions"

REFERENCE = r"^administration/(?P<slug>themes|sources)/"

urlpatterns = [
    path("sources-et-licences/", references.credits_page, name="credits"),
    path("questions/", bank.question_list, name="list"),
    path("questions/statut/", bank.change_status, name="change_status"),
    path("questions/nouvelle/", bank.choose_type, name="choose_type"),
    path("questions/nouvelle/<slug:question_type>/", bank.create_question, name="create"),
    path("questions/<int:question_id>/", bank.question_detail, name="detail"),
    path("questions/<int:question_id>/modifier/", bank.edit_question, name="edit"),
    path("questions/<int:question_id>/signaler/", bank.report_error, name="report"),
    path("questions/signalements/", bank.report_list, name="reports"),
    path("questions/signalements/<int:report_id>/classer/", bank.dismiss_report, name="dismiss"),
    path("questions/medias/", library.media_list, name="media"),
    path("questions/medias/<int:media_id>/supprimer/", library.media_delete, name="media_delete"),
    path("questions/importer/", imports.upload, name="import"),
    path("questions/importer/modele.csv", imports.template, name="import_template"),
    path("questions/importer/<int:job_id>/", imports.detail, name="import_detail"),
    path("questions/importer/<int:job_id>/confirmer/", imports.confirm, name="import_confirm"),
    path("questions/importer/<int:job_id>/refus.csv", imports.rejected, name="import_rejected"),
    re_path(REFERENCE + "$", references.reference_list, name="references"),
    re_path(REFERENCE + r"(?P<item_id>\d+)/$", references.reference_edit, name="reference_edit"),
    re_path(
        REFERENCE + r"(?P<item_id>\d+)/supprimer/$",
        references.reference_delete,
        name="reference_delete",
    ),
]
