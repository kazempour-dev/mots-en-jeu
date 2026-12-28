"""Pages for students, who have no account."""

import uuid

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.core.errors import BusinessError
from apps.core.middleware import allow_own_frame
from apps.core.ratelimit import RateLimit, client_address, is_exceeded, record_attempt
from apps.games.consumers import PLAYER_COOKIE
from apps.games.domain.fun import Reaction, colour_of
from apps.games.models import Game, Player
from apps.games.selectors import find_open_game, find_player
from apps.games.services.playing import join_game, report_game_question

COOKIE_LIFETIME = 12 * 60 * 60
# Only wrong PINs count, and a whole school may share one address.
PIN_PER_BROWSER = RateLimit("pin-browser", 10, 60)
PIN_PER_ADDRESS = RateLimit("pin-address", 300, 10 * 60)
REPORTS_PER_PLAYER = RateLimit("report-player", 5, 10 * 60)

EMPTY_PIN = "Entre le code à 6 chiffres."
WRONG_PIN = "Aucune partie n'a ce code. Vérifie les 6 chiffres."
TOO_MANY = "Trop d'essais. Attends une minute, puis réessaie."


@login_not_required
@ensure_csrf_cookie
@require_http_methods(["GET", "POST"])
def enter_pin(request: HttpRequest) -> HttpResponse:
    if request.method == "GET":
        return render(request, "games/pin.html")
    pin = "".join(request.POST.get("pin", "").split())
    if not pin:
        return render(request, "games/pin.html", {"error": EMPTY_PIN})
    game, error = _look_up(request, pin)
    if game is None:
        context = {"error": error, "pin": pin[:6]}
        return render(request, "games/pin.html", context, status=429 if error == TOO_MANY else 200)
    return redirect("games:join", game.pin)


@login_not_required
@ensure_csrf_cookie
@require_http_methods(["GET", "POST"])
def join(request: HttpRequest, pin: str) -> HttpResponse:
    game, error = _look_up(request, pin)
    if game is None:
        return render(request, "games/pin.html", {"error": error})
    player = current_player(request)
    if player and player.game_id == game.pk:
        return redirect("games:play", game.public_id)
    if request.method == "GET":
        return render(request, "games/join.html", {"game": game})

    nickname = request.POST.get("nickname", "")
    try:
        token = join_game(game, nickname)
    except BusinessError as refusal:
        context = {"game": game, "error": str(refusal), "nickname": nickname[:40]}
        return render(request, "games/join.html", context)
    return remember_player(redirect("games:play", game.public_id), token)


@login_not_required
@ensure_csrf_cookie
@require_safe
def play(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    player = current_player(request)
    if player is None or player.game.public_id != game_id:
        return redirect("games:enter_pin")
    context = {
        "game": player.game,
        "player": player,
        "colour": colour_of(player.pk),
        "reactions": list(Reaction),
    }
    response = render(request, "games/play.html", context)
    return allow_own_frame(response) if player.game.is_test else response


@login_not_required
@require_POST
def report(request: HttpRequest, game_id: uuid.UUID) -> JsonResponse:
    player = current_player(request)
    if player is None or player.game.public_id != game_id:
        return JsonResponse({"message": "Tu n'es plus dans cette partie."}, status=403)
    if is_exceeded(REPORTS_PER_PLAYER, str(player.pk)):
        return JsonResponse({"message": "Tu as déjà envoyé plusieurs signalements."}, status=429)
    position = request.POST.get("question", "")
    comment = request.POST.get("comment", "").replace("\0", "").strip()[:500]
    try:
        report_game_question(
            player, position=int(position) if position.isdecimal() else 0, comment=comment
        )
    except BusinessError as refusal:
        return JsonResponse({"message": str(refusal)}, status=400)
    record_attempt(REPORTS_PER_PLAYER, str(player.pk))
    return JsonResponse({"message": "Merci, c'est signalé."})


def current_player(request: HttpRequest) -> Player | None:
    return find_player(request.COOKIES.get(PLAYER_COOKIE))


def remember_player(response: HttpResponse, token: str) -> HttpResponse:
    response.set_cookie(
        PLAYER_COOKIE,
        token,
        max_age=COOKIE_LIFETIME,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite="Lax",
    )
    return response


def _look_up(request: HttpRequest, pin: str) -> tuple[Game | None, str]:
    """Find a game by its PIN, and count the wrong ones to stop guessing."""
    address = client_address(request)
    browser = request.META.get("CSRF_COOKIE", "")
    browser_limited = bool(browser) and is_exceeded(PIN_PER_BROWSER, browser)
    if browser_limited or is_exceeded(PIN_PER_ADDRESS, address):
        return None, TOO_MANY
    game = find_open_game(pin)
    if game is None:
        record_attempt(PIN_PER_ADDRESS, address)
        if browser:
            record_attempt(PIN_PER_BROWSER, browser)
    return game, WRONG_PIN
