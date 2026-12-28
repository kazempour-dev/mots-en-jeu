from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.core.forms import SECTIONS
from apps.core.permissions import admin_required, current_user, teacher_required
from apps.core.selectors import (
    CONTACT_PLACE,
    fill_legal_text,
    find_missing_information,
    get_site_settings,
)
from apps.core.services import save_site_settings, send_test_email


@login_not_required
@require_safe
def home(request: HttpRequest) -> HttpResponse:
    return render(request, "core/home.html")


@login_not_required
@require_safe
def privacy(request: HttpRequest) -> HttpResponse:
    return _render_legal_page(request, "Confidentialité", get_site_settings().privacy_policy, True)


@login_not_required
@require_safe
def legal_notice(request: HttpRequest) -> HttpResponse:
    return _render_legal_page(request, "Mentions légales", get_site_settings().legal_notice)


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


def _render_legal_page(
    request: HttpRequest, title: str, text: str, with_accounts: bool = False
) -> HttpResponse:
    site = get_site_settings()
    context = {
        "title": title,
        "text": fill_legal_text(text, site),
        "is_draft": not site.legal_texts_reviewed,
        "accounts_text": fill_legal_text(site.community_privacy, site) if with_accounts else "",
        # The address must be on the page, but only once.
        "has_contact": CONTACT_PLACE in text,
    }
    return render(request, "core/legal.html", context)


@teacher_required
@require_safe
def help_page(request: HttpRequest) -> HttpResponse:
    return render(request, "core/help.html")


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
        request.POST or None,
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
