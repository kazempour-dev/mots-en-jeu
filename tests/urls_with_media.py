"""The site plus its media files, which the reverse proxy serves in production."""

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.urls import path
from django.views.static import serve

from config.urls import urlpatterns as site_urls

urlpatterns = [
    *site_urls,
    path("media/<path:path>", login_not_required(serve), {"document_root": settings.MEDIA_ROOT}),
]
