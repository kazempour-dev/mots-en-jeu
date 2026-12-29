"""Everything that moves a game forward: the teacher's commands and the clock."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from fractions import Fraction
from random import SystemRandom

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.accounts.models import User
from apps.classrooms.models import Classroom
from apps.core.errors import BusinessError
from apps.core.selectors import get_site_settings
from apps.games import broadcast, presence
from apps.games.domain.mixing import choose_places, mix_kinds
from apps.games.domain.modes import Mode, weights_for
from apps.games.domain.pace import RESUME, time_on_screen
from apps.games.domain.scoring import Weights, average_points, compute_points, compute_speed
from apps.games.domain.states import Action, InvalidTransition, State, next_state
from apps.games.models import (
    AnswerValue,
    ChoicePicture,
    Game,
    GameQuestion,
    Participation,
    Player,
    Team,
)
from apps.games.selectors import active_players
from apps.games.services.limits import GUEST_QUESTIONS, check_guest_game, check_member_game
from apps.games.tokens import generate_pin
from apps.questions.domain.checking import WRONG, check_choice, check_order, check_text
from apps.questions.domain.drafts import Kind
from apps.questions.domain.drawing import Candidate
from apps.questions.domain.word_order import arrange, shuffle_words
from apps.questions.models import Question
from apps.quizzes.models import Quiz
from apps.quizzes.selectors import draft_questions, playable_items

# Answers sent just before the end need this time to travel.
NETWORK_GRACE = timedelta(milliseconds=500)
IDLE_LIMIT = timedelta(minutes=60)
# A visitor who leaves must not keep one of the few places.
GUEST_IDLE_LIMIT = timedelta(minutes=15)
PIN_ATTEMPTS = 20
_random = SystemRandom()


class StaleCommand(Exception):  # noqa: N818 - a refusal, not a failure
    """The teacher's screen was showing an older state, for example after a double click."""


@transaction.atomic
def create_game(
    quiz: Quiz,
    *,
    teacher: User,
    classroom: Classroom | None = None,
    mode: Mode = Mode.CLASSIQUE,
    team_count: int = 0,
    question_count: int = 0,
    is_shuffled: bool = False,
    is_test: bool = False,
    auto_seconds: int = 0,
) -> Game:
    """`question_count` 0 plays the whole quiz. Otherwise the questions are drawn.

    With `auto_seconds`, the clock moves the game on and shows each answer for this time.
    """
    is_by_member = not teacher.is_teacher
    if is_by_member:
        check_member_game(teacher, mode, classroom, is_test=is_test)
    _require_same_teacher(teacher.pk, classroom)
    questions = [item.question for item in playable_items(quiz)]
    if not questions:
        raise BusinessError("Ce quiz ne contient aucune question publiée.")
    if not is_test:
        questions = _choose_questions(questions, question_count, is_shuffled=is_shuffled)
    game = Game(
        title=quiz.title,
        teacher=teacher,
        quiz=quiz,
        classroom=classroom,
        mode=mode.value,
        team_count=team_count,
        auto_seconds=auto_seconds,
        is_test=is_test,
        is_by_member=is_by_member,
    )
    return _open_lobby(game, questions)


@transaction.atomic
def create_guest_game(
    question_ids: Sequence[int],
    *,
    title: str,
    mode: Mode,
    team_count: int = 0,
    auto_seconds: int = 0,
) -> Game:
    """A game without an account and without a quiz. The site chose the questions and the title."""
    check_guest_game()
    if mode is Mode.EVALUATION:
        raise BusinessError("Ce mode demande un accès enseignant.")
    # Official questions only: nothing private can enter, whatever the numbers are.
    questions = draft_questions(question_ids)[:GUEST_QUESTIONS]
    if not questions:
        raise BusinessError("Il n'y a pas encore de question pour ce choix.")
    game = Game(
        title=title,
        mode=mode.value,
        team_count=team_count,
        auto_seconds=auto_seconds,
        is_by_member=True,
    )
    return _open_lobby(game, questions)


def _open_lobby(game: Game, questions: list[Question]) -> Game:
    """Save the new game with its PIN, a copy of each question, and its teams."""
    site = get_site_settings()
    weights = weights_for(
        Mode(game.mode), Weights(site.weight_base, site.weight_speed, site.weight_accuracy)
    )
    game.weight_base = weights.base
    game.weight_speed = weights.speed
    game.weight_accuracy = weights.accuracy
    game.last_activity_at = timezone.now()
    game = _create_with_unique_pin(game)
    copies = GameQuestion.objects.bulk_create(
        _copy_question(game, question, position)
        for position, question in enumerate(questions, start=1)
    )
    ChoicePicture.objects.bulk_create(
        ChoicePicture(question=copy, position=position, image=picture)
        for copy, question in zip(copies, questions, strict=True)
        for position, picture in enumerate(question.pictures, start=1)
    )
    Team.objects.bulk_create(Team(game=game, position=n) for n in range(1, game.team_count + 1))
    return game


def end_test_games(teacher: User) -> None:
    """A teacher tries one quiz at a time, so forgotten tests do not keep a PIN."""
    running = Game.objects.exclude(state=State.FINISHED).filter(teacher=teacher, is_test=True)
    for game_id in running.values_list("pk", flat=True):
        end_game(game_id)


@transaction.atomic
def end_game(game_id: int) -> bool:
    """Stop a game from outside, whatever its screen shows. False if it was already over."""
    game = lock_game(game_id)
    if game.state == State.FINISHED:
        return False
    _finish(game)
    return True


def link_classroom(game: Game, classroom: Classroom | None) -> None:
    _require_same_teacher(game.teacher_id, classroom)
    game.classroom = classroom
    game.save(update_fields=["classroom"])


@transaction.atomic
def run_command(game_id: int, action: Action, *, seen_version: int) -> None:
    """Apply a command of the teacher, unless their screen was out of date."""
    game = lock_game(game_id)
    if game.state_version != seen_version:
        raise StaleCommand
    if action is Action.START and not active_players(game_id).exists():
        raise InvalidTransition("Nobody has joined.")
    if action is Action.NEXT:
        # Moving on by hand also ends a pause.
        game.is_paused = False
    _apply(game, action)


def move_on_if_due(game_id: int, *, now: datetime) -> bool:
    """The next step of a game that goes on by itself. Safe to call many times."""
    if not presence.present_players(game_id):
        # The network of the school is down: the questions wait for the class.
        return False
    with transaction.atomic():
        game = lock_game(game_id)
        if game.next_at is None or now < game.next_at:
            return False
        _apply(game, Action.NEXT)
    return True


@transaction.atomic
def set_paused(game_id: int, *, paused: bool) -> None:
    """Hold a game that goes on by itself. An open question still closes on time."""
    game = lock_game(game_id)
    if not game.auto_seconds or game.is_paused == paused or game.state == State.FINISHED:
        return
    now = timezone.now()
    game.is_paused = paused
    is_waiting = not paused and _time_on_screen(game) is not None
    game.next_at = now + RESUME if is_waiting else None
    game.last_activity_at = now
    game.save(update_fields=["is_paused", "next_at", "last_activity_at"])
    broadcast.host_info_changed(game_id)


def _apply(game: Game, action: Action) -> None:
    has_more = game.questions.filter(position__gt=game.current_position).exists()
    target = next_state(
        State(game.state), action, questions_remain=has_more, has_leaderboard=game.is_competitive
    )
    match target:
        case State.QUESTION_OPEN:
            _open_next_question(game)
        case State.QUESTION_CLOSED:
            if _is_counting_down(game):
                raise InvalidTransition("Nobody has seen the question yet.")
            _close_question(game, GameQuestion.CloseReason.TEACHER)
        case State.FINISHED:
            _finish(game)
        case _:
            _change_state(game, target)


@transaction.atomic
def close_if_due(game_id: int, position: int, *, now: datetime) -> bool:
    """Close the question if its time is over. Safe to call many times, from anywhere."""
    game = _lock_open_question(game_id, position)
    if game is None:
        return False
    deadline = game.questions.get(position=position).deadline
    if deadline is None or now < deadline + NETWORK_GRACE:
        return False
    _close_question(game, GameQuestion.CloseReason.DEADLINE)
    return True


def announce_question(question_id: int, *, now: datetime) -> bool:
    """Send the question at the end of its countdown, once even with several clocks."""
    waiting = GameQuestion.objects.filter(
        pk=question_id, announced_at=None, closed_at=None, opened_at__lte=now
    )
    if not waiting.update(announced_at=now):
        return False
    broadcast.state_changed(GameQuestion.objects.get(pk=question_id).game_id)
    return True


def close_if_everyone_answered(game_id: int, position: int) -> bool:
    """Close early when nobody who can still answer is left."""
    if not _everyone_answered(game_id, position):
        return False
    with transaction.atomic():
        game = _lock_open_question(game_id, position)
        if game is None:
            return False
        _close_question(game, GameQuestion.CloseReason.ALL_ANSWERED)
    return True


def end_idle_games(*, now: datetime) -> int:
    is_idle = Q(last_activity_at__lt=now - IDLE_LIMIT)
    is_idle |= Q(last_activity_at__lt=now - GUEST_IDLE_LIMIT, teacher=None)
    idle = Game.objects.exclude(state=State.FINISHED).filter(is_idle)
    ended = 0
    for game_id in idle.values_list("pk", flat=True):
        with transaction.atomic():
            game = lock_game(game_id)
            limit = GUEST_IDLE_LIMIT if game.is_by_guest else IDLE_LIMIT
            if game.state != State.FINISHED and game.last_activity_at < now - limit:
                _finish(game)
                ended += 1
    return ended


@transaction.atomic
def set_entry_locked(game_id: int, *, locked: bool) -> None:
    game = lock_game(game_id)
    game.entry_locked = locked
    game.last_activity_at = timezone.now()
    game.save(update_fields=["entry_locked", "last_activity_at"])
    broadcast.host_info_changed(game_id)


@transaction.atomic
def remove_player(game_id: int, player_id: int) -> None:
    lock_game(game_id)
    removed = active_players(game_id).filter(pk=player_id).update(removed_at=timezone.now())
    if removed:
        broadcast.player_removed(game_id, player_id)
        broadcast.host_info_changed(game_id)


def lock_game(game_id: int) -> Game:
    """Wait for other changes of this game. New answers wait too."""
    # "No key" still lets PostgreSQL check foreign keys to the game without waiting.
    return Game.objects.select_for_update(no_key=True).get(pk=game_id)


def _choose_questions(
    questions: list[Question], count: int, *, is_shuffled: bool
) -> list[Question]:
    kinds = [question.type for question in questions]
    candidates = [
        Candidate(one.pk, one.level, one.topic_id, one.type, one.image_id) for one in questions
    ]
    places = choose_places(candidates, count, _random.shuffle)
    if is_shuffled:
        _random.shuffle(places)
    return [questions[place] for place in mix_kinds(places, kinds)]


def _require_same_teacher(teacher_id: int | None, classroom: Classroom | None) -> None:
    if classroom and classroom.teacher_id != teacher_id:
        raise BusinessError("Cette classe appartient à un autre enseignant.")


def _create_with_unique_pin(game: Game) -> Game:
    for _ in range(PIN_ATTEMPTS):
        game.pin = generate_pin()
        try:
            with transaction.atomic():
                game.save(force_insert=True)
        except IntegrityError:
            # Another active game has this PIN.
            game.pk = None
            continue
        return game
    raise BusinessError("Aucun code PIN n'est libre. Réessayez dans un instant.")


def _copy_question(game: Game, question: Question, position: int) -> GameQuestion:
    draft = question.to_draft()
    is_order = draft.kind is Kind.ORDRE
    choices = shuffle_words(draft.answers, _random.shuffle) if is_order else list(draft.choices)
    return GameQuestion(
        game=game,
        original=question,
        position=position,
        type=question.type,
        level=question.level,
        topic_name=question.topic.name,
        statement=draft.statement,
        choices=choices,
        correct_choice=draft.correct_choice,
        accepted_answers=list(draft.answers),
        strict_accents=draft.strict_accents,
        explanation=draft.explanation,
        image=question.visual,
        audio=question.audio,
        time_limit=draft.time_limit,
    )


def _time_on_screen(game: Game) -> timedelta | None:
    state = State(game.state)
    return time_on_screen(state, game.auto_seconds, shows_answers=game.is_competitive)


def _change_state(game: Game, state: State) -> None:
    game.state = state.value
    game.state_version += 1
    game.last_activity_at = timezone.now()
    if state is State.FINISHED:
        game.is_paused = False
    duration = None if game.is_paused else _time_on_screen(game)
    game.next_at = game.last_activity_at + duration if duration else None
    game.save()
    broadcast.state_changed(game.pk)
    broadcast.host_info_changed(game.pk)


def _open_next_question(game: Game) -> None:
    game.current_position += 1
    question = game.questions.get(position=game.current_position)
    present = presence.present_players(game.pk)
    Participation.objects.bulk_create(
        Participation(question=question, player_id=player_id, was_present=player_id in present)
        for player_id in active_players(game.pk).values_list("pk", flat=True)
    )
    now = timezone.now()
    question.opened_at = now + timedelta(seconds=settings.GAME_COUNTDOWN_SECONDS)
    question.deadline = question.opened_at + timedelta(seconds=question.time_limit)
    # Without a countdown, the change of state below already carries the question.
    question.announced_at = None if question.opened_at > now else now
    question.save(update_fields=["opened_at", "deadline", "announced_at"])
    _change_state(game, State.QUESTION_OPEN)


def _is_counting_down(game: Game) -> bool:
    opened_at = game.questions.get(position=game.current_position).opened_at
    return bool(opened_at and opened_at > timezone.now())


def _lock_open_question(game_id: int, position: int) -> Game | None:
    """Return the locked game, or None when somebody else already closed the question."""
    game = lock_game(game_id)
    is_open = game.state == State.QUESTION_OPEN and game.current_position == position
    return game if is_open else None


def _everyone_answered(game_id: int, position: int) -> bool:
    waiting_for = Participation.objects.filter(
        question__game=game_id,
        question__position=position,
        was_present=True,
        player__removed_at=None,
        player__in=presence.present_players(game_id),
    )
    answers = list(waiting_for.values_list("answer", flat=True))
    # With nobody left online, the question simply waits for its deadline.
    return bool(answers) and None not in answers


def _close_question(game: Game, reason: GameQuestion.CloseReason) -> None:
    question = game.questions.get(position=game.current_position)
    _stamp_closed(question, reason)
    _grade(game, question)
    _change_state(game, State.QUESTION_CLOSED)


def _finish(game: Game) -> None:
    if game.state == State.QUESTION_OPEN:
        question = game.questions.get(position=game.current_position)
        _stamp_closed(question, GameQuestion.CloseReason.CANCELLED)
    game.finished_at = timezone.now()
    _change_state(game, State.FINISHED)


def _stamp_closed(question: GameQuestion, reason: GameQuestion.CloseReason) -> None:
    question.closed_at = timezone.now()
    question.close_reason = reason
    question.save(update_fields=["closed_at", "close_reason"])


def _grade(game: Game, question: GameQuestion) -> None:
    """Compute quality and points for everyone, including those who did not answer."""
    participations = list(question.participations.select_related("player", "answer"))
    earlier = _earlier_results(game, participations)
    for participation in participations:
        answer = getattr(participation, "answer", None)
        quality = _check(question, answer.value) if answer else WRONG
        speed = compute_speed(answer.elapsed_ms, question.time_limit * 1000) if answer else WRONG
        total, count = earlier.get(participation.player_id, (Fraction(0), 0))
        accuracy = (total + quality) / (count + 1)
        participation.quality = float(quality)
        participation.points = compute_points(quality, speed, accuracy, game.weights)
        participation.player.score += participation.points
    Participation.objects.bulk_update(participations, ["quality", "points"])
    Player.objects.bulk_update([item.player for item in participations], ["score"])
    if game.team_count:
        _score_teams(game, participations)


def _score_teams(game: Game, participations: Iterable[Participation]) -> None:
    """Average over the members who were there or who answered. See decision D9."""
    points: dict[int | None, list[int]] = defaultdict(list)
    for item in participations:
        was_there = item.was_present or getattr(item, "answer", None)
        if was_there and item.player.removed_at is None:
            points[item.player.team_id].append(item.points or 0)
    teams = list(game.teams.all())
    for team in teams:
        team.score += average_points(points[team.pk])
    Team.objects.bulk_update(teams, ["score"])


def _earlier_results(
    game: Game, participations: Iterable[Participation]
) -> dict[int, tuple[Fraction, int]]:
    """For each player, the sum of qualities and the number of graded questions so far."""
    graded = Participation.objects.filter(
        player__in=[item.player_id for item in participations], quality__isnull=False
    )
    rows = graded.values_list("player").annotate(total=Sum("quality"), count=Count("pk"))
    return {player_id: (Fraction(total), count) for player_id, total, count in rows}


def _check(question: GameQuestion, value: AnswerValue) -> Fraction:
    if isinstance(value, int):
        return check_choice(value, question.correct_choice or 0)
    if isinstance(value, list):
        return check_order(arrange(question.choices, value) or [], question.accepted_answers)
    return check_text(value, question.accepted_answers, strict_accents=question.strict_accents)
