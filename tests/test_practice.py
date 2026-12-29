from typing import Any

import pytest
from django.contrib.sessions.models import Session
from django.test import Client

from apps.accounts.models import User
from apps.practice import views
from apps.practice.domain.run import Run, read_answer
from apps.practice.selectors import draw_questions, results_by_topic
from apps.questions.domain.drafts import Kind
from apps.questions.models import ErrorReport, Question, Status, Topic
from tests.factories import make_draft, make_question

CHOOSE = "/entrainement/"
QUESTION = "/entrainement/question/"
NEXT = "/entrainement/suite/"
SUMMARY = "/entrainement/bilan/"
RETRY = "/entrainement/erreurs/"
REPORT = "/entrainement/signaler/"
TEXT = {"kind": Kind.TEXTE, "choices": (), "correct_choice": None, "answers": ("été",)}
ORDER = {"kind": Kind.ORDRE, "choices": (), "correct_choice": None, "answers": ("Je", "suis")}


def publish(editor: User, **changes: Any) -> Question:
    return make_question(editor, status=Status.PUBLISHED, **changes)


def start(client: Client, count: int = 5) -> str:
    data = {"niveau": "A1", "topic": "", "count": count}
    return client.post(CHOOSE, data, follow=True).text


def reply(client: Client, value: str, number: int = 1) -> str:
    return client.post(QUESTION, {"answer": value, "number": number}, follow=True).text


class TestReading:
    @pytest.mark.parametrize("raw", ["", "0", "3", "x", "-1", "²", "999"])
    def test_impossible_choices(self, raw: str) -> None:
        assert read_answer(raw, make_draft(), []) is None

    def test_choice_text_and_order(self) -> None:
        choice = read_answer("2", make_draft(), [])
        assert choice
        assert (choice.text, float(choice.quality)) == ("Choix B", 1)
        text = read_answer(" ete ", make_draft(**TEXT), [])
        assert text
        assert (text.text, float(text.quality)) == ("ete", 0.5)
        assert read_answer("x" * 201, make_draft(**TEXT), []) is None
        assert read_answer(" ", make_draft(**TEXT), []) is None
        order = read_answer("2,1", make_draft(**ORDER), ["suis", "Je"])
        assert order
        assert (order.text, float(order.quality)) == ("Je suis", 1)
        for raw in ("1", "1,1", "1,2,3", "a,b", ""):
            assert read_answer(raw, make_draft(**ORDER), ["suis", "Je"]) is None

    def test_mistakes_include_accents(self) -> None:
        run = Run(level="A1", questions=[7, 8, 9], qualities=[1, 0.5, 0], current=3)
        assert run.mistakes == [8, 9]


@pytest.mark.django_db
class TestJourney:
    def test_answer_retry_and_finish(self, client: Client, teacher: User) -> None:
        publish(teacher, explanation="Explication test")
        before = start(client)
        assert "Nombre réduit à 1" in before
        assert "Explication test" not in before
        assert "Bonne réponse" not in before
        # During a question, only « Arrêter » leads away from it.
        assert "Arrêter</a>" in before
        assert "<nav" not in before and "<footer" not in before
        assert "Donne une réponse." in reply(client, "9")

        page = reply(client, "1")
        assert "Faux" in page
        assert (
            'Bonne réponse\N{NO-BREAK SPACE}: <strong class="solution__answer">Choix B</strong>'
            in page
        )
        assert "Explication test" in page
        # Sending the form again does not change the answer.
        assert "Faux" in reply(client, "2")
        page = client.post(NEXT, {"number": 1}, follow=True).text
        assert "Refaire mes erreurs (1)" in page
        # The same button pressed twice does not skip anything.
        assert "Refaire mes erreurs (1)" in client.post(NEXT, {"number": 1}, follow=True).text

        assert "Question 1 sur 1" in client.post(RETRY, follow=True).text
        assert "Juste" in reply(client, "2")
        assert "Ta réponse est juste." in client.post(NEXT, {"number": 1}, follow=True).text

    def test_word_order(self, client: Client, teacher: User) -> None:
        publish(teacher, **ORDER)
        assert "data-word-order" in start(client)
        assert client.session[views.SESSION_KEY]["words"] == ["suis", "Je"]
        assert "Place tous les mots." in reply(client, "1")
        page = reply(client, "2,1")
        assert "Juste" in page
        assert "complète\N{NO-BREAK SPACE}: <strong" in page and ">Je suis</strong>" in page

    def test_accent_mistake(self, client: Client, teacher: User) -> None:
        publish(teacher, **TEXT)
        start(client)
        page = reply(client, "ete")
        assert "Attention aux accents" in page
        assert ">été</strong>" in page

    def test_only_published_questions_of_the_level(self, client: Client, teacher: User) -> None:
        make_question(teacher)
        assert "pas encore de question" in client.get(CHOOSE, {"niveau": "A1"}).text.replace(
            "&#x27;", "'"
        )
        question = publish(teacher, statement="Question B1")
        Question.objects.filter(pk=question.pk).update(level="B1")
        page = client.get(CHOOSE, {"niveau": "B1"}).text
        assert "Articles" in page and "1 question</span>" in page
        assert "Choisis ton niveau" in client.get(CHOOSE, {"niveau": "Z9"}).text

    def test_archived_question_is_skipped(self, client: Client, teacher: User) -> None:
        publish(teacher)
        publish(teacher, statement="Question test 2")
        start(client)
        first = client.session[views.SESSION_KEY]["questions"][0]
        Question.objects.filter(pk=first).update(status=Status.ARCHIVED)
        assert "Question 1 sur 1" in client.get(QUESTION).text
        Question.objects.update(status=Status.ARCHIVED)
        assert "ne sont plus disponibles" in client.get(QUESTION, follow=True).text

    def test_pages_without_a_run(self, client: Client) -> None:
        for url in (QUESTION, SUMMARY):
            assert "Choisis un entraînement" in client.get(url, follow=True).text
        for url in (NEXT, RETRY, REPORT):
            assert "Choisis un entraînement" in client.post(url, follow=True).text

    def test_summary_waits_for_the_last_question(self, client: Client, teacher: User) -> None:
        publish(teacher)
        start(client)
        assert client.get(SUMMARY).headers["Location"] == QUESTION
        # The next question needs an answer first.
        assert "Question 1 sur 1" in client.post(NEXT, {"number": 1}, follow=True).text

    def test_report(self, client: Client, teacher: User, monkeypatch: pytest.MonkeyPatch) -> None:
        publish(teacher)
        start(client)
        client.post(REPORT, {"comment": "Trop tôt"})
        assert not ErrorReport.objects.exists()
        reply(client, "2")
        assert "écris pas ton nom." in client.get(QUESTION).text
        assert "c'est signalé" in client.post(
            REPORT, {"comment": "Erreur test"}, follow=True
        ).text.replace("&#x27;", "'")
        assert "Raccourcis" in client.post(REPORT, {"comment": "x" * 501}, follow=True).text
        monkeypatch.setattr(views, "is_exceeded", lambda *_: True)
        assert "Trop de signalements" in client.post(REPORT, follow=True).text
        assert ErrorReport.objects.get().comment == "Erreur test"

    def test_nothing_is_stored_outside_the_session(self, client: Client, teacher: User) -> None:
        publish(teacher)
        start(client)
        reply(client, "2")
        assert Session.objects.count() == 1
        client.session.flush()
        assert not Session.objects.exists()


# What the browser remembers


def test_the_summary_gives_the_results_by_topic(client: Client, teacher: User) -> None:
    other = Topic.objects.create(name="Autre thème")
    first, second = publish(teacher), publish(teacher, topic=other)
    results = results_by_topic([first.pk, second.pk, first.pk], [1, 0.5, 0])
    assert {(r.name, r.right, r.wrong) for r in results} == {
        ("Articles", 1, 1),
        ("Autre thème", 0, 1),
    }
    start(client)
    for number in (1, 2):
        reply(client, "2", number)
        client.post(NEXT, {"number": number})
    page = client.get(SUMMARY).text
    assert page.count("data-result ") == 2
    assert 'id="keep-progress" data-run="' in page
    assert "Question test" not in page


def test_a_mix_shares_the_questions_between_its_topics(client: Client, teacher: User) -> None:
    topics = [Topic.objects.get(name="Articles"), Topic.objects.create(name="Autre thème")]
    for topic in topics:
        for _ in range(6):
            publish(teacher, topic=topic)
    drawn = draw_questions("A1", topics, 5)
    assert sorted(Question.objects.filter(pk__in=drawn, topic=t).count() for t in topics) == [2, 3]
    data = {"niveau": "A1", "count": 5, "mix": [topics[1].pk]}
    client.post(CHOOSE, data)
    run = client.session[views.SESSION_KEY]
    assert set(Question.objects.filter(pk__in=run["questions"]).values_list("topic__name")) == {
        ("Autre thème",)
    }
    assert "Ce choix n'est plus possible" in client.post(CHOOSE, data | {"mix": ["x"]}).text
