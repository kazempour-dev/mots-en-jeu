from django.contrib.auth.views import LogoutView, PasswordResetDoneView
from django.urls import path

from apps.accounts import views

app_name = "accounts"

urlpatterns = [
    path("connexion/", views.LoginView.as_view(), name="login"),
    path("deconnexion/", LogoutView.as_view(), name="logout"),
    path("mot-de-passe-oublie/", views.PasswordResetView.as_view(), name="password_reset"),
    path(
        "mot-de-passe-oublie/envoye/",
        PasswordResetDoneView.as_view(template_name="accounts/password_reset_done.html"),
        name="password_reset_done",
    ),
    path(
        "mot-de-passe-oublie/<uidb64>/<token>/",
        views.PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path("invitation/<str:token>/", views.accept_invitation, name="accept_invitation"),
    path("espace/", views.dashboard, name="dashboard"),
    path("espace/profil/", views.profile, name="profile"),
    path("espace/profil/mot-de-passe/", views.PasswordChangeView.as_view(), name="password_change"),
    path("administration/utilisateurs/", views.users, name="users"),
    path(
        "administration/utilisateurs/<int:user_id>/desactiver/",
        views.deactivate_user,
        name="deactivate_user",
    ),
    path(
        "administration/utilisateurs/<int:user_id>/reactiver/",
        views.reactivate_user,
        name="reactivate_user",
    ),
    path(
        "administration/invitations/<int:invitation_id>/renvoyer/",
        views.resend_invitation,
        name="resend_invitation",
    ),
    path(
        "administration/invitations/<int:invitation_id>/annuler/",
        views.cancel_invitation,
        name="cancel_invitation",
    ),
]
