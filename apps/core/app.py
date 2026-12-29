"""The installed application: its description, its service worker and what this one keeps."""

from hashlib import sha256
from typing import Any

from django.contrib.staticfiles.storage import staticfiles_storage
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.urls import reverse

ICONS = (
    ("img/icons/icon-192.png", "192x192", "any"),
    ("img/icons/icon-512.png", "512x512", "any"),
    ("img/icons/maskable-512.png", "512x512", "maskable"),
)
SCREENSHOTS = (
    ("img/app/telephone-accueil.png", "780x1688", "narrow", "Entrer dans une partie avec un code"),
    ("img/app/telephone-niveaux.png", "780x1688", "narrow", "Choisir son niveau"),
    ("img/app/ordinateur-accueil.png", "1280x800", "wide", "Le site sur un ordinateur"),
)
# What the page without a connection needs.
OFFLINE_FILES = (
    "css/tokens.css",
    "css/site.css",
    "js/memory.js",
    "fonts/outfit.woff2",
)


def describe_app(name: str) -> dict[str, Any]:
    """The web manifest."""
    home = reverse("core:home")
    shortcuts = (
        ("Rejoindre une partie", reverse("games:enter_pin"), "img/icons/rejoindre-96.png"),
        ("S'entraîner", reverse("practice:choose"), "img/icons/entrainement-96.png"),
    )
    return {
        # Never change it: phones would see another application.
        "id": home,
        "name": name,
        "short_name": name,
        "description": "Quiz de français en direct et entraînement libre.",
        "lang": "fr",
        "dir": "ltr",
        "start_url": home,
        "scope": home,
        "display": "standalone",
        "background_color": "#f8f6f1",
        "theme_color": "#0b5c68",
        "categories": ["education"],
        "icons": [
            {"src": static(path), "sizes": size, "type": "image/png", "purpose": purpose}
            for path, size, purpose in ICONS
        ],
        "shortcuts": [
            {
                "name": title,
                "url": address,
                "icons": [{"src": static(path), "sizes": "96x96", "type": "image/png"}],
            }
            for title, address, path in shortcuts
        ],
        "screenshots": [
            {
                "src": static(path),
                "sizes": size,
                "type": "image/png",
                "form_factor": form,
                "label": label,
            }
            for path, size, form, label in SCREENSHOTS
        ],
    }


def write_worker() -> str:
    """The service worker changes as soon as one static file changes, so phones notice it."""
    files = [static(path) for path in OFFLINE_FILES]
    versions = getattr(staticfiles_storage, "hashed_files", {})
    parts = [*files, *sorted(versions.values()), render_to_string("core/offline.html")]
    version = sha256("\n".join(parts).encode()).hexdigest()[:12]
    return render_to_string("core/worker.js", {"name": f"mej-app-{version}", "files": files})
