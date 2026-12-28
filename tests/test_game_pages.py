import pytest
from django.test import Client
from django.urls import reverse

from apps.accounts.models import User
from apps.games.consumers import PLAYER_COOKIE
from apps.games.domain.states import Action
from apps.games.models import Game, Player
from apps.games.services import hosting
from apps.questions.models import ErrorReport, Question, Status
from tests.conftest import PASSWORD
from tests.factories import add_player, make_game, make_question, make_quiz

pytestmark = pytest.mark.django_db
PIN_URL = "/rejoindre/"


@pytest.fixture
def game(teacher: User) -> Game:
    return make_game(teacher)


def wrong_pin(game: Game) -> str:
    return "000000" if game.pin != "000000" else "000001"


def test_student_joins_with_the_pin(client: Client, game: Game) -> None:
    spaced = f"{game.pin[:3]} {game.pin[3:]}"
    response = client.post(PIN_URL, {"pin": spaced})
    join_url = reverse("games:join", args=[game.pin])
    assert response.headers["Location"] == join_url
    help_text = "Prénom ou pseudonyme. N'écris pas ton nom de famille."
    assert help_text in client.get(join_url).text

    response = client.post(join_url, {"nickname": "Alice"})
    play_url = reverse("games:play", args=[game.public_id])
    assert response.headers["Location"] == play_url
    cookie = response.cookies[PLAYER_COOKIE]
    assert cookie["httponly"]
    assert cookie["samesite"] == "Lax"
    assert cookie.value not in Player.objects.get().token_hash
    assert "Alice" in client.get(play_url).text
    # Coming back with the QR code does not create a second player.
    assert client.get(join_url).headers["Location"] == play_url


def test_wrong_pin_and_wrong_nickname(client: Client, game: Game) -> None:
    assert "Aucune partie" in client.post(PIN_URL, {"pin": wrong_pin(game)}).text
    assert "Entre le code à 6 chiffres." in client.post(PIN_URL, {"pin": " "}).text
    assert "Aucune partie" in client.get("/rejoindre/<b>/").text
    join_url = reverse("games:join", args=[game.pin])
    page = client.post(join_url, {"nickname": "<"}).text
    assert 'aria-invalid="true"' in page
    assert 'value="&lt;"' in page


def test_pin_guessing_is_limited(game: Game) -> None:
    guesser = Client()
    guesser.get(PIN_URL)
    for _ in range(10):
        assert guesser.post(PIN_URL, {"pin": wrong_pin(game)}).status_code == 200
    assert guesser.post(PIN_URL, {"pin": game.pin}).status_code == 429
    # The rest of the class, behind the same address, is not blocked.
    classmate = Client()
    classmate.get(PIN_URL)
    assert classmate.post(PIN_URL, {"pin": game.pin}).status_code == 302


def test_game_page_needs_its_own_cookie(client: Client, game: Game) -> None:
    play_url = reverse("games:play", args=[game.public_id])
    assert client.get(play_url).headers["Location"] == PIN_URL
    assert client.post(reverse("games:report", args=[game.public_id])).status_code == 403


def test_student_reports_an_error(client: Client, game: Game) -> None:
    _, token = add_player(game, "Alice")
    client.cookies[PLAYER_COOKIE] = token
    url = reverse("games:report", args=[game.public_id])
    data = {"question": "1", "comment": "Erreur\0 test"}
    assert client.post(url, data).status_code == 400
    data["comment"] = "Erreur test"
    hosting.run_command(game.pk, Action.START, seen_version=1)
    hosting.run_command(game.pk, Action.CLOSE, seen_version=2)
    assert client.post(url, data).json() == {"message": "Merci, c'est signalé."}
    assert ErrorReport.objects.get().comment == "Erreur test"
    for _ in range(4):
        client.post(url, data)
    assert client.post(url, data).status_code == 429


def test_teacher_launches_and_resumes(teacher_client: Client, teacher: User) -> None:
    playable = make_question(teacher, status=Status.PUBLISHED)
    archived = make_question(teacher, status=Status.PUBLISHED, statement="Archivée")
    quiz = make_quiz(teacher, playable, archived)
    Question.objects.filter(pk=archived.pk).update(status=Status.ARCHIVED)
    launch = reverse("games:launch", args=[quiz.pk])
    assert "1 question du quiz ne sera pas jouée" in teacher_client.get(launch).text

    response = teacher_client.post(launch, {"mode": "classique"})
    game = Game.objects.get()
    host_url = reverse("games:host", args=[game.public_id])
    assert response.headers["Location"] == host_url
    page = teacher_client.get(host_url).text
    assert f"{game.pin[:3]} {game.pin[3:]}" in page
    assert "Reprendre" in teacher_client.get(reverse("games:list")).text
    hosting.run_command(game.pk, Action.END, seen_version=1)
    assert "Voir le rapport" in teacher_client.get(reverse("games:list")).text


def test_empty_quiz_cannot_be_launched(teacher_client: Client, teacher: User) -> None:
    quiz = make_quiz(teacher)
    launch = reverse("games:launch", args=[quiz.pk])
    assert "aucune question publiée" in teacher_client.get(launch).text
    assert "aucune question publiée" in teacher_client.post(launch, follow=True).text


def test_qr_code_is_a_picture(teacher_client: Client, game: Game) -> None:
    response = teacher_client.get(reverse("games:qr_code", args=[game.public_id]))
    assert response.headers["Content-Type"] == "image/svg+xml"
    assert b"<svg" in response.content


def test_games_of_other_teachers_are_hidden(admin_client: Client, game: Game) -> None:
    other = Client()
    other.force_login(User.objects.create_user("autre@example.test", "Autre", PASSWORD))
    for name in ("host", "qr_code"):
        url = reverse(f"games:{name}", args=[game.public_id])
        assert other.get(url).status_code == 404
        assert admin_client.get(url).status_code == 200
    assert game.title not in other.get(reverse("games:list")).text
