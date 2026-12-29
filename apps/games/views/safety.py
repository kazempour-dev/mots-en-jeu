"""Reports of players, and the page where administrators watch the games."""

import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.core.errors import BusinessError
from apps.core.permissions import admin_required, current_user, owner_required
from apps.core.selectors import get_site_settings
from apps.games.forms import GameReportForm
from apps.games.models import Game
from apps.games.selectors import with_player_count
from apps.games.services import safety
from apps.games.services.hosting import end_game
from apps.games.services.limits import running_games
from apps.games.views.student import current_player


@login_not_required
@never_cache
@require_http_methods(["GET", "POST"])
def report_game(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    """« Signaler cette partie », in its own tab: the game goes on in the other one."""
    player = current_player(request)
    if player is None or player.game.public_id != game_id:
        return redirect("games:enter_pin")
    form = GameReportForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        try:
            safety.report_game(player, **form.cleaned_data)
        except BusinessError as error:
            form.add_error(None, str(error))
        else:
            return render(request, "games/report_sent.html", {"game": player.game})
    return render(request, "games/report_game.html", {"game": player.game, "form": form})


@admin_required
@require_safe
def moderation(request: HttpRequest) -> HttpResponse:
    context = {
        "running": with_player_count(running_games().filter(is_test=False)),
        "reports": safety.open_reports(),
        "member_games_are_open": get_site_settings().member_games_are_open,
        "guest_games_are_open": get_site_settings().guest_games_are_open,
    }
    return render(request, "games/moderation.html", context)


@admin_required
@require_POST
def stop(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = get_object_or_404(Game, public_id=game_id)
    if end_game(game.pk):
        messages.success(request, f"La partie « {game.title} » est arrêtée.")
    else:
        messages.info(request, "Cette partie était déjà terminée.")
    return redirect("games:moderation")


@admin_required
@require_POST
def close_reports(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    safety.close_reports(get_object_or_404(Game, public_id=game_id).pk)
    messages.success(request, "Le signalement est classé.")
    return redirect("games:moderation")


@owner_required
@require_POST
def switch_member_games(request: HttpRequest) -> HttpResponse:
    are_open = "open" in request.POST
    ended = safety.set_member_games(are_open=are_open, by=current_user(request))
    if are_open:
        messages.success(request, "Les membres peuvent de nouveau lancer des parties.")
    else:
        messages.success(request, f"Les parties des membres sont arrêtées. Terminées : {ended}.")
    return redirect("games:moderation")


@owner_required
@require_POST
def switch_guest_games(request: HttpRequest) -> HttpResponse:
    are_open = "open" in request.POST
    ended = safety.set_guest_games(are_open=are_open, by=current_user(request))
    if are_open:
        messages.success(request, "Tout le monde peut de nouveau créer une partie sans compte.")
    else:
        messages.success(request, f"Les parties sans compte sont arrêtées. Terminées : {ended}.")
    return redirect("games:moderation")
