import pytest
from django.test import Client
from django.urls import reverse

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.core.models import SiteSettings
from apps.core.selectors import get_site_settings
from apps.questions.models import Question, Status
from apps.quizzes import services
from apps.quizzes.models import Quiz
from tests.conftest import PASSWORD
from tests.factories import make_question, make_quiz

pytestmark = pytest.mark.django_db


@pytest.fixture
def colleague(db: None) -> User:
    return User.objects.create_user("collegue@example.test", "Collegue Test", PASSWORD)


def published(editor: User, count: int = 1) -> list[Question]:
    return [
        make_question(editor, status=Status.PUBLISHED, statement=f"Question test {n}")
        for n in range(1, count + 1)
    ]


def statements(quiz: Quiz) -> list[str]:
    return [item.question.statement for item in quiz.items.order_by("position")]


def test_teacher_builds_a_quiz(teacher_client: Client, teacher: User) -> None:
    first, second, third = published(teacher, 3)
    response = teacher_client.post(reverse("quizzes:new_by_hand"), {"title": "Quiz test"})
    quiz = Quiz.objects.get()
    add_url = reverse("quizzes:add_questions", args=[quiz.pk])
    assert response.headers["Location"] == add_url

    ids = [first.pk, second.pk, third.pk, "abc"]
    page = teacher_client.post(add_url, {"question": ids}, follow=True)
    assert "Questions ajoutées : 3." in page.text
    assert "Aucune autre question" in page.text

    items = {item.question_id: item.pk for item in quiz.items.all()}
    for question, action in ((third, "up"), (first, "up"), (third, "down"), (second, "remove")):
        url = reverse("quizzes:change_item", args=[quiz.pk, items[question.pk]])
        teacher_client.post(url, {action: ""})
    assert statements(quiz) == ["Question test 1", "Question test 3"]

    teacher_client.post(reverse("quizzes:rename", args=[quiz.pk]), {"title": "Nouveau titre"})
    teacher_client.post(reverse("quizzes:rename", args=[quiz.pk]), {"title": ""})
    assert "Nouveau titre" in teacher_client.get(reverse("quizzes:detail", args=[quiz.pk])).text

    delete_url = reverse("quizzes:delete", args=[quiz.pk])
    assert "Supprimer « Nouveau titre »" in teacher_client.get(delete_url).text
    teacher_client.post(delete_url)
    assert not Quiz.objects.exists()
    assert Question.objects.count() == 3


def test_only_playable_questions_are_offered(teacher_client: Client, teacher: User) -> None:
    make_question(teacher, statement="Pas publiée")
    playable = published(teacher)[0]
    quiz = make_quiz(teacher)
    assert services.add_questions(quiz, Question.objects.values_list("pk", flat=True)) == 1
    assert statements(quiz) == [playable.statement]
    page = teacher_client.get(
        reverse("quizzes:add_questions", args=[make_quiz(teacher).pk]), {"text": "ordre"}
    )
    assert "ne correspond à ces filtres" in page.text


def test_archived_question_is_flagged(teacher_client: Client, teacher: User) -> None:
    question = published(teacher)[0]
    quiz = make_quiz(teacher, question)
    Question.objects.update(status=Status.ARCHIVED)
    page = teacher_client.get(reverse("quizzes:detail", args=[quiz.pk]))
    assert "Ne sera pas jouée" in page.text


def test_quiz_size_is_limited(teacher: User) -> None:
    get_site_settings()
    SiteSettings.objects.update(quiz_max_questions=3)
    quiz = make_quiz(teacher)
    with pytest.raises(BusinessError, match="3 questions au maximum"):
        services.add_questions(quiz, [question.pk for question in published(teacher, 4)])
    assert not quiz.items.exists()


def test_shared_quiz_can_be_copied_but_not_changed(
    teacher_client: Client, teacher: User, colleague: User
) -> None:
    quiz = make_quiz(colleague, *published(colleague, 2))
    detail = reverse("quizzes:detail", args=[quiz.pk])
    copy = reverse("quizzes:copy", args=[quiz.pk])
    assert teacher_client.get(detail).status_code == 404
    assert teacher_client.post(copy).status_code == 404

    colleague_client = Client()
    colleague_client.force_login(colleague)
    share = reverse("quizzes:share", args=[quiz.pk])
    assert "Prof Test" in colleague_client.get(share).text
    colleague_client.post(share, {"teachers": [teacher.pk]})

    page = teacher_client.get(detail).text
    assert "Ce quiz appartient à Collegue Test" in page
    assert "Retirer" not in page
    for name in ("rename", "add_questions", "share", "delete"):
        url = reverse(f"quizzes:{name}", args=[quiz.pk])
        assert teacher_client.post(url, {"title": "Volé"}).status_code == 404
    assert teacher_client.get(reverse("games:launch", args=[quiz.pk])).status_code == 200

    teacher_client.post(copy)
    duplicate = Quiz.objects.get(owner=teacher)
    assert statements(duplicate) == statements(quiz)
    colleague_client.post(share, {})
    assert teacher_client.get(detail).status_code == 404


def test_admin_sees_every_quiz(admin_client: Client, colleague: User) -> None:
    quiz = make_quiz(colleague)
    assert "Quiz des autres comptes" in admin_client.get(reverse("quizzes:list")).text
    assert admin_client.get(reverse("quizzes:share", args=[quiz.pk])).status_code == 200
