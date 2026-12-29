from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.views import LogoutView, PasswordResetDoneView
from django.urls import path
from django.views.generic import TemplateView

from apps.accounts.views import login, profile, registration, users
from apps.core.permissions import before_two_steps, signed_in_required

app_name = "accounts"

urlpatterns = [
    path("connexion/", login.LoginView.as_view(), name="login"),
    path("connexion/code/", login.login_code, name="login_code"),
    path("deconnexion/", signed_in_required(before_two_steps(LogoutView.as_view())), name="logout"),
    path("mot-de-passe-oublie/", login.PasswordResetView.as_view(), name="password_reset"),
    path(
        "mot-de-passe-oublie/envoye/",
        PasswordResetDoneView.as_view(template_name="accounts/password_reset_done.html"),
        name="password_reset_done",
    ),
    path(
        "mot-de-passe-oublie/<uidb64>/<token>/",
        login.PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path("invitation/<str:token>/", login.accept_invitation, name="accept_invitation"),
    path("inscription/", registration.register, name="register"),
    path(
        "inscription/envoyee/",
        login_not_required(TemplateView.as_view(template_name="accounts/registration_sent.html")),
        name="registration_sent",
    ),
    path(
        "inscription/<str:token>/", registration.confirm_registration, name="confirm_registration"
    ),
    path("espace/profil/adresse/", registration.change_email, name="change_email"),
    path(
        "espace/profil/adresse/<str:token>/",
        registration.confirm_email_change,
        name="confirm_email_change",
    ),
    path("espace/profil/supprimer/", registration.close_account, name="close_account"),
    path(
        "administration/utilisateurs/<int:user_id>/supprimer/",
        registration.erase_user,
        name="erase_user",
    ),
    path("espace/", profile.dashboard, name="dashboard"),
    path("espace/enseignant/", profile.ask_to_teach, name="ask_to_teach"),
    path("espace/visite/", profile.finish_tour, name="finish_tour"),
    path("espace/profil/", profile.profile, name="profile"),
    path("espace/profil/mot-de-passe/", login.PasswordChangeView.as_view(), name="password_change"),
    path("espace/profil/deux-etapes/", profile.two_step_setup, name="two_step_setup"),
    path("espace/profil/protection/", profile.two_step_offer, name="two_step_offer"),
    path("espace/profil/appareils/", profile.forget_device, name="forget_device"),
    path("espace/profil/deux-etapes/codes/", profile.recovery_codes, name="recovery_codes"),
    path(
        "espace/profil/deux-etapes/desactiver/", profile.two_step_disable, name="two_step_disable"
    ),
    path("administration/utilisateurs/", users.users, name="users"),
    path("administration/demandes/<int:request_id>/", users.decide_teacher, name="decide_teacher"),
    path(
        "administration/utilisateurs/<int:user_id>/desactiver/",
        users.deactivate_user,
        name="deactivate_user",
    ),
    path(
        "administration/utilisateurs/<int:user_id>/reactiver/",
        users.reactivate_user,
        name="reactivate_user",
    ),
    path("administration/utilisateurs/<int:user_id>/role/", users.change_role, name="change_role"),
    path(
        "administration/utilisateurs/<int:user_id>/deux-etapes/",
        users.reset_two_steps,
        name="reset_two_steps",
    ),
    path(
        "administration/invitations/<int:invitation_id>/renvoyer/",
        users.resend_invitation,
        name="resend_invitation",
    ),
    path(
        "administration/invitations/<int:invitation_id>/annuler/",
        users.cancel_invitation,
        name="cancel_invitation",
    ),
]
