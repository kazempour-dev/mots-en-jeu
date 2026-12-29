import uuid
from typing import Any

from django.contrib import messages
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST, require_safe

from apps.classrooms.models import Classroom
from apps.classrooms.selectors import visible_classrooms
from apps.core.csv_files import csv_response
from apps.core.errors import BusinessError
from apps.core.permissions import current_user, signed_in_required, teacher_required
from apps.games.forms import GameClassroomForm
from apps.games.models import Game
from apps.games.selectors import active_players, ranked_teams
from apps.games.services.hosting import link_classroom
from apps.questions.models import QuestionType
from apps.quizzes.services import create_review_quiz
from apps.reports import exports, selectors
from apps.reports.domain.rates import MIN_RELIABLE, REVIEW_BELOW
from apps.reports.forms import ComparisonForm


@signed_in_required
@require_safe
def game_report(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = _get_game(request, game_id)
    if not current_user(request).is_teacher:
        return _general_results(request, game)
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


def _general_results(request: HttpRequest, game: Game) -> HttpResponse:
    """For members: no name, and neither the text nor the answer of a question."""
    report = selectors.build_report(Game.objects.filter(pk=game.pk))
    context = {
        "game": game,
        "total": report.total,
        "player_count": active_players(game.pk).count(),
        "topics": report.topics,
        "to_review": [topic for topic in report.topics if topic.percent < REVIEW_BELOW],
        "questions": [
            {
                "level": rate.level,
                "topic": rate.topic,
                "type": QuestionType(rate.type).label,
                "percent": rate.percent,
            }
            for rate in report.questions
        ],
        "min_reliable": MIN_RELIABLE,
    }
    return render(request, "reports/general.html", context)


@signed_in_required
@require_POST
def review_game(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = _get_game(request, game_id)
    report = selectors.build_report(Game.objects.filter(pk=game.pk))
    back = redirect("reports:game", game_id)
    return _create_review(request, report, f"Révision – {game.title}", back)


@teacher_required
@require_POST
def review_classroom(request: HttpRequest, classroom_id: int) -> HttpResponse:
    classroom = _get_classroom(request, classroom_id)
    games = selectors.finished_games(current_user(request)).filter(classroom=classroom)
    back = redirect("reports:classroom", classroom_id)
    title = f"Révision – {classroom.name}"
    return _create_review(request, selectors.build_report(games), title, back)


@teacher_required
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


@teacher_required
@require_safe
def export_game_questions(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = _get_game(request, game_id)
    report = selectors.build_report(Game.objects.filter(pk=game.pk))
    name = f"questions-{_day(game)}-{game.pin}.csv"
    return csv_response(exports.export_questions(report.questions), name)


@teacher_required
@require_safe
def export_game_players(request: HttpRequest, game_id: uuid.UUID) -> HttpResponse:
    game = _get_game(request, game_id)
    content = exports.export_players(selectors.player_results(game))
    return csv_response(content, f"joueurs-{_day(game)}-{game.pin}.csv")


@teacher_required
@require_safe
def classroom_report(request: HttpRequest, classroom_id: int) -> HttpResponse:
    classroom = _get_classroom(request, classroom_id)
    games = selectors.finished_games(current_user(request)).filter(classroom=classroom)
    context = {
        "classroom": classroom,
        "report": selectors.build_report(games),
        "games": selectors.game_rates(games),
        "min_reliable": MIN_RELIABLE,
        **_comparison(request, games),
    }
    return render(request, "reports/classroom.html", context)


@teacher_required
@require_safe
def export_classroom(request: HttpRequest, classroom_id: int) -> HttpResponse:
    classroom = _get_classroom(request, classroom_id)
    games = selectors.finished_games(current_user(request)).filter(classroom=classroom)
    content = exports.export_questions(selectors.build_report(games).questions)
    return csv_response(content, f"classe-{classroom.pk}-{classroom.school_year}.csv")


def _create_review(
    request: HttpRequest, report: selectors.Report, title: str, back: HttpResponse
) -> HttpResponse:
    ids = selectors.questions_to_review(report)
    try:
        quiz = create_review_quiz(title=title, owner=current_user(request), question_ids=ids)
    except BusinessError as error:
        messages.info(request, str(error))
        return back
    messages.success(request, "Voici un quiz de révision. Vous pouvez le modifier.")
    return redirect("quizzes:detail", quiz.pk)


def _comparison(request: HttpRequest, games: QuerySet[Game]) -> dict[str, Any]:
    """By default, the first game of the class and its latest one."""
    if games.count() < 2:
        return {}
    ordered = games.order_by("finished_at")
    form = ComparisonForm(request.GET if "avant" in request.GET else None, games=ordered)
    chosen = form.cleaned_data if form.is_valid() else {}
    before = chosen.get("avant") or ordered[0]
    after = chosen.get("apres") or ordered.reverse()[0]
    return {"comparison_form": form, "comparison": selectors.compare_games(before, after)}


def _get_game(request: HttpRequest, game_id: uuid.UUID) -> Game:
    games = selectors.finished_games(current_user(request))
    return get_object_or_404(games, public_id=game_id)


def _get_classroom(request: HttpRequest, classroom_id: int) -> Classroom:
    return get_object_or_404(visible_classrooms(current_user(request)), pk=classroom_id)


def _day(game: Game) -> str:
    return f"{game.finished_at:%Y-%m-%d}"
