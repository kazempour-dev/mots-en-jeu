import uuid

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST, require_safe

from apps.classrooms.models import Classroom
from apps.classrooms.selectors import visible_classrooms
from apps.core.csv_files import csv_response
from apps.core.permissions import current_user
from apps.games.forms import GameClassroomForm
from apps.games.models import Game
from apps.games.selectors import ranked_teams
from apps.games.services.hosting import link_classroom
from apps.reports import exports, selectors
from apps.reports.domain.rates import MIN_RELIABLE


@require_safe
def game_report(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = _get_game(request, game_id)
    context = {
        "game": game,
        "report": selectors.build_report(Game.objects.filter(pk=game.pk)),
        "players": selectors.player_results(game),
        "teams": ranked_teams(game.pk),
        "question_count": game.questions.count(),
        "form": GameClassroomForm(None, teacher=game.teacher, current=game.classroom),
        "min_reliable": MIN_RELIABLE,
    }
    return render(request, "reports/game.html", context)


@require_POST
def change_classroom(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = _get_game(request, game_id)
    form = GameClassroomForm(request.POST, teacher=game.teacher)
    if form.is_valid():
        link_classroom(game, form.cleaned_data["classroom"])
        messages.success(request, "La classe de la partie est enregistrée.")
    else:
        messages.error(request, "Cette classe n'existe plus. Choisissez-en une autre.")
    return redirect("reports:game", game_id)


@require_safe
def export_game_questions(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = _get_game(request, game_id)
    report = selectors.build_report(Game.objects.filter(pk=game.pk))
    name = f"questions-{_day(game)}-{game.pin}.csv"
    return csv_response(exports.export_questions(report.questions), name)


@require_safe
def export_game_players(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = _get_game(request, game_id)
    content = exports.export_players(selectors.player_results(game))
    return csv_response(content, f"joueurs-{_day(game)}-{game.pin}.csv")


@require_safe
def classroom_report(request: HttpRequest, classroom_id: int) -> HttpResponse:
    classroom = _get_classroom(request, classroom_id)
    games = selectors.finished_games(current_user(request)).filter(classroom=classroom)
    context = {
        "classroom": classroom,
        "report": selectors.build_report(games),
        "games": selectors.game_rates(games),
        "min_reliable": MIN_RELIABLE,
    }
    return render(request, "reports/classroom.html", context)


@require_safe
def export_classroom(request: HttpRequest, classroom_id: int) -> HttpResponse:
    classroom = _get_classroom(request, classroom_id)
    games = selectors.finished_games(current_user(request)).filter(classroom=classroom)
    content = exports.export_questions(selectors.build_report(games).questions)
    return csv_response(content, f"classe-{classroom.pk}-{classroom.school_year}.csv")


def _get_game(request: HttpRequest, game_id: uuid.UUID) -> Game:
    games = selectors.finished_games(current_user(request))
    return get_object_or_404(games, public_id=game_id)


def _get_classroom(request: HttpRequest, classroom_id: int) -> Classroom:
    return get_object_or_404(visible_classrooms(current_user(request)), pk=classroom_id)


def _day(game: Game) -> str:
    return f"{game.finished_at:%Y-%m-%d}"
