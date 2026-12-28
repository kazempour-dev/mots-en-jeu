"""Phase 5 of the live game: `ordre`, images, audio and teams."""

import pytest
from django.db import IntegrityError, transaction
from django.test import Client
from django.urls import reverse

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.games.domain.scoring import average_points
from apps.games.domain.states import Action
from apps.games.models import Game, Player, Team
from apps.games.selectors import host_info, personal_state, public_state
from apps.games.services import hosting
from apps.questions.domain.drafts import Kind
from apps.questions.models import Question
from apps.questions.services.media import delete_media
from tests.factories import MP3, add_file, add_player, make_game, make_image
from tests.test_game_services import answer, command, refusal

pytestmark = pytest.mark.django_db
WORDS = ("Je", "suis", "là")
ORDER = {"kind": Kind.ORDRE, "choices": (), "correct_choice": None, "answers": WORDS}


def test_average_points() -> None:
    assert [average_points(points) for points in ([], [0], [1, 2], [1, 1, 2])] == [0, 0, 2, 1]


def test_word_order_question(teacher: User) -> None:
    game = make_game(teacher, ORDER)
    alice, _ = add_player(game, "Alice")
    bob, _ = add_player(game, "Bob")
    command(game, Action.START)
    state = public_state(game.pk)
    shown = state["question"]["choices"]
    assert sorted(shown) == sorted(WORDS)
    assert shown != list(WORDS)
    assert "solution" not in state

    right = [shown.index(word) + 1 for word in WORDS]
    for impossible in (right[:2], [1, 1, 2], 1, "Je suis là"):
        assert refusal(lambda value=impossible: answer(alice, value)) == "invalid_message"  # type: ignore[misc]
    answer(alice, right, after=0)
    answer(alice, right)
    assert refusal(lambda: answer(alice, right[::-1])) == "already_answered"
    answer(bob, [1, 2, 3])
    command(game, Action.CLOSE)
    solution = public_state(game.pk)["solution"]
    assert (solution["text"], solution["distribution"]) == ("Je suis là", [1, 1])
    assert personal_state(alice.pk, game.state, 1)["answer"] == right
    assert dict(Player.objects.values_list("nickname", "score")) == {"Alice": 1000, "Bob": 0}


def test_image_and_audio_are_shown_and_kept(teacher: User) -> None:
    game = make_game(teacher)
    assert game.quiz
    image, audio = (
        add_file(teacher, "image", make_image()),
        add_file(teacher, "audio", MP3, name="son"),
    )
    Question.objects.update(image=image, audio=audio)
    game = hosting.create_game(game.quiz, teacher=teacher)
    # The question loses its files afterwards, but the game keeps its own copy.
    Question.objects.update(image=None, audio=None)
    with pytest.raises(BusinessError, match="servi dans une partie"):
        delete_media(image, user=teacher)
    add_player(game, "Alice")
    command(game, Action.START)
    question = public_state(game.pk)["question"]
    assert question["image"] == {"address": image.file.url, "text": "Image test"}
    assert question["audio"] == audio.file.url


def test_teams_are_balanced(teacher: User) -> None:
    game = make_game(teacher, team_count=3)
    players = [add_player(game, f"Joueur test {n}")[0] for n in range(7)]
    teams = [player.team.position for player in players if player.team]
    assert teams == [1, 2, 3, 1, 2, 3, 1]
    # The next player takes the free place.
    hosting.remove_player(game.pk, players[1].pk)
    late, _ = add_player(game, "Retard")
    assert str(late.team) == "Équipe 2"
    assert host_info(game.pk)["players"][0]["team_position"] == 1


def test_team_score_is_the_average_of_its_members(teacher: User) -> None:
    game = make_game(teacher, {}, {}, team_count=2)
    alice, _ = add_player(game, "Alice")
    bob, _ = add_player(game, "Bob")
    chloe, _ = add_player(game, "Chloé")
    # Absent from the start: does not lower the average of team 2.
    add_player(game, "Absent", connected=False)
    command(game, Action.START)
    answer(alice, 2, after=0)
    answer(bob, 2, after=0)
    command(game, Action.CLOSE)
    command(game, Action.NEXT)

    # Team 1 is Alice (1000) and Chloé (silent), team 2 is Bob alone.
    teams = public_state(game.pk)["teams"]
    assert [(team["name"], team["rank"], team["score"]) for team in teams] == [
        ("Équipe 2", 1, 1000),
        ("Équipe 1", 2, 500),
    ]
    state = personal_state(chloe.pk, game.state, 1)
    assert (state["team"], state["team_rank"]) == ("Équipe 1", 2)

    # A removed member no longer counts.
    command(game, Action.NEXT)
    answer(alice, 2, position=2, after=0)
    hosting.remove_player(game.pk, chloe.pk)
    command(game, Action.CLOSE)
    assert Team.objects.get(position=1).score == 1500


def test_a_game_without_teams_does_not_mention_them(teacher: User) -> None:
    game = make_game(teacher)
    player, _ = add_player(game, "Alice")
    command(game, Action.START)
    command(game, Action.END)
    assert "teams" not in public_state(game.pk)
    assert "team" not in personal_state(player.pk, game.state, 1)


def test_launch_with_teams(teacher_client: Client, teacher: User) -> None:
    quiz = make_game(teacher).quiz
    assert quiz
    launch = reverse("games:launch", args=[quiz.pk])
    for impossible in (1, 7, "x"):
        teacher_client.post(launch, {"mode": "equipes", "team_count": impossible})
    assert Game.objects.count() == 1
    teacher_client.post(launch, {"mode": "equipes", "team_count": 4})
    game = Game.objects.latest("pk")
    assert (game.team_count, game.teams.count()) == (4, 4)
    add_player(game, "Alice")
    command(game, Action.END)
    page = teacher_client.get(reverse("reports:game", args=[game.public_id])).text
    assert "Équipe 4" in page


def test_database_refuses_one_team(teacher: User) -> None:
    game = make_game(teacher)
    with pytest.raises(IntegrityError), transaction.atomic():
        Game.objects.filter(pk=game.pk).update(team_count=1)
