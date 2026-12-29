from django.urls import path

from apps.core import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("robots.txt", views.robots, name="robots"),
    path("sitemap.xml", views.sitemap, name="sitemap"),
    path("site.webmanifest", views.manifest, name="manifest"),
    path("application.js", views.worker, name="worker"),
    path("hors-connexion/", views.offline, name="offline"),
    path("installer/", views.install, name="install"),
    path("confidentialite/", views.privacy, name="privacy"),
    path("preferences/", views.preferences, name="preferences"),
    path("mentions-legales/", views.legal_notice, name="legal_notice"),
    path("communaute/regles/", views.community_rules, name="community_rules"),
    path("aide/", views.help_page, name="help"),
    path("aide/premiere-partie/", views.first_game, name="first_game"),
    path("aide/guide/", views.guide, name="guide"),
    path("administration/reglages/", views.site_settings, name="site_settings"),
    path("administration/reglages/e-mail-de-test/", views.test_email, name="test_email"),
    path(
        "administration/reglages/<slug:slug>/",
        views.site_settings_section,
        name="site_settings_section",
    ),
]
