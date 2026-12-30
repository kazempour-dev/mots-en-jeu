"""A game without an account: create it, show it on a big screen, and nothing else.

The right to host is the number of the game in the session of this browser. It opens no other page.
"""

import random
import uuid

from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from apps.core.errors import BusinessError
from apps.core.forms import draw_count
from apps.core.question_count import GAME_SECONDS
from apps.core.ratelimit import RateLimit, client_network, take_turn
from apps.core.selectors import get_site_settings
from apps.games.consumers import GUEST_GAME
from apps.games.domain.states import State
from apps.games.forms import GuestGameForm
from apps.games.models import Game
from apps.games.selectors import find_guest_game
from apps.games.services.hosting import create_guest_game, end_game
from apps.games.services.limits import GUEST_PLAYERS
from apps.games.views.teacher import host_context, qr_image
from apps.questions.domain.drawing import balanced_mix
from apps.questions.models import Level
from apps.questions.selectors import list_candidates, list_topic_tiles, offered_levels
from apps.quizzes.domain.mix import propose_title

# A class may share one address. The limits for all visitors together are in `limits.py`.
GAMES_PER_BROWSER = RateLimit("guest-browser", 6, 60 * 60)
GAMES_PER_ADDRESS = RateLimit("guest-address", 12, 60 * 60)
TOO_MANY = "Beaucoup de parties viennent d'être créées ici. Réessaie dans une heure."


@login_not_required
@never_cache
@require_http_methods(["GET", "POST"])
def create(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        # An account has its own page, with its own limits.
        return redirect("quizzes:new")
    if not get_site_settings().guest_games_are_open:
        return render(request, "games/guest_closed.html")
    form = GuestGameForm(request.POST if request.method == "POST" else None)
    status = 200
    if form.is_valid():
        if not _may_create(request):
            form.add_error(None, TOO_MANY)
            status = 429
        else:
            try:
                game = _create(request, form)
            except BusinessError as error:
                form.add_error(None, str(error))
            else:
                return redirect("games:guest_host", game.public_id)
    former = _own_game(request)
    chosen_levels = form["levels"].value() or []
    chosen_topics = {str(pk) for pk in form["topics"].value() or []}
    groups = list_topic_tiles(Level.values)
    context = {
        "form": form,
        "most_players": GUEST_PLAYERS,
        "running": former if former and former.state != State.FINISHED else None,
        "levels": offered_levels(),
        "groups": groups,
        "chosen_levels": chosen_levels,
        "chosen_topics": chosen_topics,
        "choice": draw_count(
            form,
            "count",
            available=sum(tile.count for _, tiles in groups for tile in tiles),
            seconds=GAME_SECONDS,
        ),
    }
    return render(request, "games/guest_new.html", context, status=status)


@login_not_required
@never_cache
@require_safe
def host(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = _own_game(request)
    if game is None or game.public_id != game_id:
        return redirect("games:guest_new")
    return render(request, "games/host.html", host_context(game))


@login_not_required
@never_cache
@require_safe
def qr_code(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = _own_game(request)
    if game is None or game.public_id != game_id:
        raise Http404
    return qr_image(game)


def _own_game(request: HttpRequest) -> Game | None:
    return find_guest_game(request.session.get(GUEST_GAME))


def _may_create(request: HttpRequest) -> bool:
    # The address counts first: a robot without cookies has a new session each time.
    if not take_turn(GAMES_PER_ADDRESS, client_network(request)):
        return False
    if not request.session.session_key:
        # Give this browser a session now, so that its very first game already counts.
        request.session.create()
    key = request.session.session_key
    # The key exists after `create`; refuse rather than skip the count if it somehow does not.
    return key is not None and take_turn(GAMES_PER_BROWSER, key)


def _create(request: HttpRequest, form: GuestGameForm) -> Game:
    data = form.cleaned_data
    topics = list(data["topics"])
    candidates = list_candidates(data["levels"], [topic.pk for topic in topics])
    former = _own_game(request)
    game = create_guest_game(
        balanced_mix(candidates, data["count"], random.shuffle),
        title=propose_title(
            sorted({candidate.level for candidate in candidates}), [one.name for one in topics]
        ),
        mode=data["mode"],
        team_count=data["team_count"],
        auto_seconds=data["auto_seconds"],
    )
    if former:
        # One game for each browser.
        end_game(former.pk)
    request.session[GUEST_GAME] = str(game.public_id)
    return game
