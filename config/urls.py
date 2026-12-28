from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.decorators import login_not_required
from django.urls import include, path
from django.views.static import serve

from apps.accounts.views.login import technical_admin_login

urlpatterns = [
    path("", include("apps.core.urls")),
    path("", include("apps.accounts.urls")),
    path("", include("apps.questions.urls")),
    path("", include("apps.quizzes.urls")),
    path("", include("apps.classrooms.urls")),
    path("", include("apps.games.urls")),
    path("", include("apps.practice.urls")),
    path("", include("apps.reports.urls")),
    path("", include("apps.community.urls")),
    # Replaces Django's own admin login, which has no limit on failed attempts.
    path("technique/login/", technical_admin_login),
    path("technique/", admin.site.urls),
    # Only active with DEBUG. In production, the reverse proxy serves these files.
    *static(
        settings.MEDIA_URL,
        view=login_not_required(serve),
        document_root=settings.MEDIA_ROOT,
    ),
]
