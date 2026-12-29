"""Launching games and showing them on the big screen."""

import io
import uuid
from typing import Any

import segno
from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.core.errors import BusinessError
from apps.core.forms import draw_count
from apps.core.middleware import allow_own_frame
from apps.core.permissions import current_user, signed_in_required, teacher_required
from apps.core.question_count import GAME_SECONDS
from apps.core.ratelimit import RateLimit, take_turn
from apps.games.domain import sounds
from apps.games.domain.fun import Reaction
from apps.games.domain.states import State
from apps.games.forms import LaunchForm
from apps.games.models import Game
from apps.games.selectors import awards_of, games_of, real_games_of, with_player_count
from apps.games.services.hosting import create_game
from apps.games.services.playing import start_test_game
from apps.games.views.student import current_player, remember_player
from apps.quizzes.selectors import playable_items, visible_quizzes

HISTORY_PAGE_SIZE = 50
TESTS_PER_MEMBER = RateLimit("member-tests", 10, 24 * 60 * 60)


@signed_in_required
@require_safe
def game_list(request: HttpRequest) -> HttpResponse:
    games = with_player_count(real_games_of(current_user(request)))
    finished = games.filter(state=State.FINISHED)
    context = {
        "running": games.exclude(state=State.FINISHED),
        "page": Paginator(finished, HISTORY_PAGE_SIZE).get_page(request.GET.get("page")),
    }
    return render(request, "games/list.html", context)


@signed_in_required
@require_http_methods(["GET", "POST"])
def launch(request: HttpRequest, quiz_id: int) -> HttpResponse:
    user = current_user(request)
    quiz = get_object_or_404(visible_quizzes(user), pk=quiz_id)
    questions = [item.question for item in playable_items(quiz)]
    data = request.POST if request.method == "POST" else None
    form = LaunchForm(data, teacher=user, available=len(questions))
    if form.is_valid():
        try:
            game = create_game(quiz, teacher=user, **form.cleaned_data)
        except BusinessError as error:
            messages.error(request, str(error))
            return redirect("quizzes:detail", quiz_id)
        return redirect("games:host", game.public_id)
    context = {
        "quiz": quiz,
        "form": form,
        "question_count": len(questions),
        "choice": draw_count(
            form, "question_count", available=len(questions), seconds=GAME_SECONDS
        ),
        "skipped_count": quiz.items.count() - len(questions),
        # Answer time only: explanations and rankings depend on the teacher.
        "minutes": -(-sum(question.time_limit for question in questions) // 60),
    }
    return render(request, "games/launch.html", context)


@signed_in_required
@require_POST
def try_quiz(request: HttpRequest, quiz_id: int) -> HttpResponse:
    """Start a game that the teacher plays alone."""
    user = current_user(request)
    quiz = get_object_or_404(visible_quizzes(user), pk=quiz_id)
    if not user.is_teacher and not take_turn(TESTS_PER_MEMBER, str(user.pk)):
        messages.error(request, "Vous avez fait beaucoup d'essais aujourd'hui. Revenez demain.")
        return redirect("quizzes:detail", quiz_id)
    try:
        game, token = start_test_game(quiz, teacher=user)
    except BusinessError as error:
        messages.error(request, str(error))
        return redirect("quizzes:detail", quiz_id)
    return remember_player(redirect("games:test", game.public_id), token)


@signed_in_required
@require_safe
def test_screens(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    """The big screen and the phone of a test game, side by side."""
    game = get_object_or_404(games_of(current_user(request)), public_id=game_id, is_test=True)
    player = current_player(request)
    if game.state == State.FINISHED or player is None or player.game_id != game.pk:
        messages.error(request, "Cet essai est terminé. Vous pouvez en commencer un autre.")
        return (
            redirect("quizzes:detail", game.quiz_id) if game.quiz_id else redirect("quizzes:list")
        )
    return render(request, "games/test.html", {"game": game})


@signed_in_required
@require_safe
def host(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = get_object_or_404(games_of(current_user(request)), public_id=game_id)
    response = render(request, "games/host.html", host_context(game))
    return allow_own_frame(response) if game.is_test else response


def host_context(game: Game) -> dict[str, Any]:
    """The big screen. The answers arrive later, by WebSocket."""
    qr_view = "games:guest_qr_code" if game.is_by_guest else "games:qr_code"
    return {
        "game": game,
        "qr_address": reverse(qr_view, args=[game.public_id]),
        "pin": f"{game.pin[:3]} {game.pin[3:]}",
        "reactions": list(Reaction),
        "join_address": settings.PUBLIC_BASE_URL.partition("://")[2],
        "join_link": settings.PUBLIC_BASE_URL + reverse("games:join", args=[game.pin]),
        "lobby_tracks": sounds.LOBBY_TRACKS,
        "question_tracks": sounds.QUESTION_TRACKS,
        "sound_files": sounds.FILES,
    }


@signed_in_required
@require_safe
def listen(request: HttpRequest) -> HttpResponse:
    """Every sound of the big screen, to choose the music before a lesson."""
    context = {
        "groups": [
            ("attente", "Musique d'attente", sounds.LOBBY_TRACKS),
            ("question", "Musique des questions", sounds.QUESTION_TRACKS),
        ],
        "effects": sounds.EFFECTS,
    }
    return render(request, "games/sounds.html", context)


@teacher_required
@require_safe
def certificate(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    """A page to print. The name is typed in the browser and never sent to the server."""
    games = real_games_of(current_user(request)).filter(state=State.FINISHED)
    game = get_object_or_404(games, public_id=game_id)
    titles = ["Participation", *(award.title for award in awards_of(game))]
    return render(request, "games/certificate.html", {"game": game, "titles": titles})


@signed_in_required
@require_safe
def qr_code(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = get_object_or_404(games_of(current_user(request)), public_id=game_id)
    return qr_image(game)


@signed_in_required
@require_safe
def poster(request: HttpRequest) -> HttpResponse:
    """A page to print once: a game has a new code each time, so it opens the entry page only."""
    address = settings.PUBLIC_BASE_URL.partition("://")[2] + reverse("games:enter_pin")
    return render(request, "games/poster.html", {"address": address})


@signed_in_required
@require_safe
def poster_qr_code(request: HttpRequest) -> HttpResponse:
    return _qr_image(reverse("games:enter_pin"))


def qr_image(game: Game) -> HttpResponse:
    return _qr_image(reverse("games:join", args=[game.pin]))


def _qr_image(path: str) -> HttpResponse:
    address = settings.PUBLIC_BASE_URL + path
    output = io.BytesIO()
    segno.make(address, micro=False).save(output, kind="svg", scale=10, border=2, light="white")
    return HttpResponse(output.getvalue(), content_type="image/svg+xml")
