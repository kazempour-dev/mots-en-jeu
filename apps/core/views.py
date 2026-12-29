from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.core.app import describe_app, write_worker
from apps.core.forms import SECTIONS
from apps.core.permissions import (
    admin_required,
    current_user,
    signed_in_required,
    teacher_required,
)
from apps.core.public_pages import indexed_addresses
from apps.core.selectors import (
    CONTACT_PLACE,
    fill_legal_text,
    find_missing_information,
    get_site_settings,
)
from apps.core.services import save_site_settings, send_test_email
from apps.core.stored_data import STORED_ITEMS


@login_not_required
@require_safe
def home(request: HttpRequest) -> HttpResponse:
    return render(request, "core/home.html")


@login_not_required
@require_safe
def privacy(request: HttpRequest) -> HttpResponse:
    return _render_legal_page(request, "Confidentialité", "privacy_policy", stored=STORED_ITEMS)


@login_not_required
@require_safe
def preferences(request: HttpRequest) -> HttpResponse:
    """Empty for the server: the browser of the visitor fills this page."""
    return render(request, "core/preferences.html")


@login_not_required
@require_safe
def legal_notice(request: HttpRequest) -> HttpResponse:
    return _render_legal_page(request, "Mentions légales", "legal_notice")


@login_not_required
@require_safe
def community_rules(request: HttpRequest) -> HttpResponse:
    """Read before opening an account, so it is public."""
    site = get_site_settings()
    context = {
        "title": "Règles de la communauté",
        "text": fill_legal_text(site.community_rules, site),
        "has_contact": True,
        "is_draft": not site.community_texts_reviewed,
    }
    return render(request, "core/legal.html", context)


@login_not_required
@require_safe
def robots(request: HttpRequest) -> HttpResponse:
    """Nothing is forbidden here: a page must be read to see that it refuses search engines."""
    address = settings.PUBLIC_BASE_URL + reverse("core:sitemap")
    text = f"User-agent: *\nDisallow:\n\nSitemap: {address}\n"
    return HttpResponse(text, content_type="text/plain; charset=utf-8")


@login_not_required
@require_safe
def sitemap(request: HttpRequest) -> HttpResponse:
    addresses = [settings.PUBLIC_BASE_URL + address for address in indexed_addresses()]
    context = {"addresses": addresses}
    return render(request, "core/sitemap.xml", context, content_type="application/xml")


@login_not_required
@require_safe
def manifest(request: HttpRequest) -> HttpResponse:
    data = describe_app(get_site_settings().site_name)
    return JsonResponse(data, content_type="application/manifest+json")


@login_not_required
@require_safe
def worker(request: HttpRequest) -> HttpResponse:
    """At the root of the site, because a service worker only sees what is below it."""
    is_on = get_site_settings().app_is_on
    script = write_worker() if is_on else render_to_string("core/worker_off.js")
    response = HttpResponse(script, content_type="text/javascript; charset=utf-8")
    response.headers["Cache-Control"] = "no-cache"
    return response


@login_not_required
@require_safe
def offline(request: HttpRequest) -> HttpResponse:
    """What the installed application shows without a connection. The same page for everybody."""
    return render(request, "core/offline.html")


@login_not_required
@require_safe
def install(request: HttpRequest) -> HttpResponse:
    return render(request, "core/install.html")


def _render_legal_page(request: HttpRequest, title: str, name: str, **more: object) -> HttpResponse:
    site = get_site_settings()
    text = getattr(site, name)
    context = {
        "title": title,
        "text": fill_legal_text(text, site),
        "is_draft": not site.legal_texts_reviewed,
        "changed_on": getattr(site, f"{name}_changed_on"),
        # The address must be on the page, but only once.
        "has_contact": CONTACT_PLACE in text,
    } | more
    return render(request, "core/legal.html", context)


@signed_in_required
@require_safe
def help_page(request: HttpRequest) -> HttpResponse:
    is_teacher = current_user(request).is_teacher
    return render(request, "core/help.html" if is_teacher else "core/help_member.html")


@signed_in_required
@require_safe
def first_game(request: HttpRequest) -> HttpResponse:
    """« Créer ma première partie », for somebody who never hosted a game."""
    return render(request, "core/first_game.html")


@teacher_required
@require_safe
def guide(request: HttpRequest) -> HttpResponse:
    """One page to print and keep next to the computer."""
    address = settings.PUBLIC_BASE_URL.partition("://")[2]
    return render(request, "core/guide.html", {"address": address})


@admin_required
@require_safe
def site_settings(request: HttpRequest) -> HttpResponse:
    missing = find_missing_information(get_site_settings())
    sections = [
        {
            "slug": slug,
            "title": form.title,
            "summary": form.summary,
            "missing": missing.get(slug, []),
        }
        for slug, form in SECTIONS.items()
    ]
    context = {"sections": sections, "is_complete": not any(missing.values())}
    return render(request, "core/site_settings.html", context)


@admin_required
@require_http_methods(["GET", "POST"])
def site_settings_section(request: HttpRequest, slug: str) -> HttpResponse:
    if slug not in SECTIONS:
        raise Http404
    form = SECTIONS[slug](
        request.POST if request.method == "POST" else None,
        instance=get_site_settings(),
        is_owner=current_user(request).is_owner,
    )
    if form.is_valid():
        save_site_settings(
            form.instance,
            fields=form._meta.fields or [],
            editor=current_user(request),
            blocked_words=form.cleaned_data.get("blocked_words"),
        )
        messages.success(request, f"« {form.title} » : les changements sont enregistrés.")
        return redirect("core:site_settings")
    context = {"form": form, "slug": slug, "sender": settings.DEFAULT_FROM_EMAIL}
    return render(request, "core/site_settings_section.html", context)


@admin_required
@require_POST
def test_email(request: HttpRequest) -> HttpResponse:
    user = current_user(request)
    if send_test_email(user, site_name=get_site_settings().site_name):
        messages.success(request, f"L'e-mail de test est parti vers {user.email}.")
    else:
        messages.error(
            request,
            "L'e-mail n'est pas parti. Vérifiez les lignes EMAIL du fichier .env sur le serveur.",
        )
    return redirect("core:site_settings_section", slug="services")
