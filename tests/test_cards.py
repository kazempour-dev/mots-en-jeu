"""The cards of levels and topics, and the automatic quiz."""

import random
from collections import Counter
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.test import Client
from django.urls import reverse

from apps.accounts.models import User
from apps.core.ratelimit import RateLimit
from apps.questions.domain.cards import LEVEL_CARDS, TONES, Group, find_card, sorting_key
from apps.questions.domain.drawing import Candidate, balanced_mix
from apps.questions.models import Question, Status, Topic
from apps.questions.selectors import list_topic_tiles
from apps.questions.views import bank
from apps.quizzes import services, views
from apps.quizzes.domain.mix import (
    MAX_TITLE,
    QuizDraft,
    propose_title,
)
from apps.quizzes.models import Quiz
from tests.factories import make_question

NEW = "/quiz/nouveau/"
REVIEW = "/quiz/nouveau/questions/"
MAX_PICTURE = 25 * 1024
NAMED = [
    "Adjectifs",
    "Articles",
    "Être et avoir",
    "Famille",
    "Négation",
    "Nombres et heure",
    "Nourriture",
    "Possessifs",
    "Présent",
    "Questions",
    "Comparaison",
    "Futur",
    "Imparfait",
    "Lieux et prépositions",
    "Logement",
    "Passé composé",
    "Pronoms compléments",
    "Quantités",
    "Santé",
    "Voyages et transports",
    "Conditionnel",
    "Connecteurs",
    "Discours rapporté",
    "Environnement",
    "Hypothèse avec si",
    "Plus-que-parfait",
    "Pronoms relatifs",
    "Subjonctif",
    "Travail",
    "Voix passive",
]


class TestCards:
    def test_every_topic_of_the_site_has_its_card(self) -> None:
        for name in NAMED:
            card = find_card(name)
            assert card.group in (Group.VOCABULARY, Group.GRAMMAR), name
            assert card.example, name
            assert bool(card.picture) != bool(card.lines), name
            assert 1 <= card.tone <= TONES

    def test_pictures_exist_and_are_light(self) -> None:
        pictures = [card.picture for card in LEVEL_CARDS]
        pictures += [find_card(name).picture for name in NAMED]
        for picture in filter(None, pictures):
            path = finders.find(picture)
            assert path, picture
            text = Path(path).read_text()
            assert len(text.encode()) <= MAX_PICTURE
            # A drawing loads nothing and runs nothing.
            assert "<script" not in text and "href" not in text

    def test_unknown_topic_shows_its_own_name(self) -> None:
        card = find_card("Thème test")
        assert (card.group, card.lines) == (Group.OTHER, ("Thème test",))

    def test_french_order(self) -> None:
        names = ["Futur", "Être et avoir", "Articles"]
        assert sorted(names, key=sorting_key) == ["Articles", "Être et avoir", "Futur"]


def candidates(level: str, topic: int, kinds: str, start: int) -> list[Candidate]:
    return [Candidate(start + n, level, topic, kind) for n, kind in enumerate(kinds)]


class TestMix:
    def draw(self, pool: list[Candidate], count: int, seed: int = 1) -> list[Candidate]:
        found = {item.pk: item for item in pool}
        chosen = balanced_mix(pool, count, random.Random(seed).shuffle)
        assert len(chosen) == len(set(chosen))
        return [found[pk] for pk in chosen]

    @pytest.mark.parametrize("seed", range(5))
    def test_levels_topics_and_types_are_even(self, seed: int) -> None:
        kinds = "qqqqqqqqqqqttttoooii"
        pool = [
            *candidates("A1", 1, kinds, 100),
            *candidates("A1", 2, kinds, 200),
            *candidates("B1", 3, kinds, 300),
        ]
        chosen = self.draw(pool, 12, seed)
        assert Counter(item.level for item in chosen) == {"A1": 6, "B1": 6}
        assert Counter(item.topic for item in chosen) == {1: 3, 2: 3, 3: 6}
        used = Counter(item.kind for item in chosen).values()
        # Not always 3 of each: a topic may have used up its rare types.
        assert len(used) == 4 and max(used) - min(used) <= 2
        assert [item.level for item in chosen] == ["A1"] * 6 + ["B1"] * 6

    def test_a_small_topic_is_completed_by_the_others(self) -> None:
        pool = [*candidates("A1", 1, "q", 1), *candidates("A1", 2, "q" * 9, 10)]
        chosen = self.draw(pool, 5)
        assert Counter(item.topic for item in chosen) == {1: 1, 2: 4}
        assert len(self.draw(pool, 20)) == 10
        assert self.draw([], 5) == []

    @pytest.mark.parametrize("seed", range(5))
    def test_a_picture_comes_back_only_at_the_end(self, seed: int) -> None:
        images = [7, 7, 7, 8, None, None]
        pool = [Candidate(n, "A1", 1, "q", image) for n, image in enumerate(images)]
        assert Counter(item.image for item in self.draw(pool, 4, seed)) == {7: 1, 8: 1, None: 2}
        assert len(self.draw(pool, 6, seed)) == 6

    def test_more_topics_than_questions(self) -> None:
        pool = [
            item
            for topic in range(30)
            for item in candidates(("A1", "A2", "B1")[topic % 3], topic, "qt", topic * 10)
        ]
        chosen = self.draw(pool, 10)
        assert len({item.topic for item in chosen}) == 10
        assert sorted(Counter(item.level for item in chosen).values()) == [3, 3, 4]

    def test_draft_changes(self) -> None:
        draft = QuizDraft(title="", questions=[1, 2, 3], seen=[1, 2, 3])
        draft.move(1, up=True)
        draft.move(3, up=False)
        draft.move(9, up=True)
        assert draft.questions == [1, 2, 3]
        draft.move(3, up=True)
        draft.replace(1, 4)
        draft.remove(2)
        draft.remove(9)
        assert (draft.questions, draft.seen) == ([4, 3], [1, 2, 3, 4])

    def test_titles(self) -> None:
        assert propose_title(["A1"], ["Famille", "Santé"]) == "A1 – Famille, Santé"
        assert propose_title(["A1", "A2", "B1"], []) == "A1, A2 et B1 – Tous les thèmes"
        assert propose_title(["A1"], list("abcd")) == "A1 – 4 thèmes"
        assert len(propose_title(["A1"], ["x" * 60, "y" * 60])) == MAX_TITLE


@pytest.fixture
def official(teacher: User) -> list[Question]:
    """Six questions about articles in A1, and two about food in A2."""
    food = Topic.objects.get_or_create(name="Nourriture")[0]
    questions = []
    for number in range(1, 9):
        question = make_question(
            teacher, status=Status.PUBLISHED, statement=f"Question test {number}"
        )
        if number > 6:
            question.topic, question.level = food, "A2"
            question.save()
        questions.append(question)
    return questions


def ask(client: Client, **data: object) -> str:
    return client.post(NEW, {"count": "5", **data}, follow=True).text


def drafted(client: Client) -> list[int]:
    return list(client.session[views.DRAFT_KEY]["questions"])


@pytest.mark.django_db
class TestAutomaticQuiz:
    def test_from_the_cards_to_the_saved_quiz(
        self, teacher_client: Client, teacher: User, official: list[Question]
    ) -> None:
        page = teacher_client.get(NEW).text
        assert "Nourriture" in page and "2 questions · A2" in page
        page = ask(teacher_client, levels="A1")
        assert "Vérifier le quiz" in page and "✓ Bonne réponse" in page
        assert "A1 – Tous les thèmes" in page
        assert not Quiz.objects.exists()

        first, second, *_, last = before = drafted(teacher_client)
        sent = {"title": "Titre test", "down": str(first)}
        page = teacher_client.post(REVIEW, sent, follow=True).text
        assert "Titre test" in page
        assert drafted(teacher_client)[:2] == [second, first]
        teacher_client.post(REVIEW, {"title": "Titre test", "remove": str(last)})
        teacher_client.post(REVIEW, {"title": "Titre test", "replace": str(second)})
        chosen = drafted(teacher_client)
        # The sixth question is the only one that was not shown yet.
        (new,) = {question.pk for question in official[:6]} - set(before)
        assert chosen[0] == new and len(chosen) == 4
        page = teacher_client.post(REVIEW, {"title": "x", "replace": str(new)}, follow=True).text
        assert "déjà vu toutes les questions" in page

        page = teacher_client.post(REVIEW, {"title": " ", "save": ""}, follow=True).text
        assert "Donnez un titre" in page
        page = teacher_client.post(REVIEW, {"title": "Quiz test", "save": ""}, follow=True).text
        assert "Le quiz est enregistré." in page
        quiz = Quiz.objects.get(owner=teacher, title="Quiz test")
        assert list(quiz.items.values_list("question_id", flat=True)) == chosen
        # Nothing is left to save twice.
        assert teacher_client.get(REVIEW).headers["Location"] == NEW

    def test_several_levels_and_topics(
        self, teacher_client: Client, official: list[Question]
    ) -> None:
        topics = [question.topic_id for question in (official[0], official[-1])]
        page = ask(teacher_client, levels=["A1", "A2"], topics=topics)
        assert "A1 et A2 – Articles, Nourriture" in page
        chosen = Question.objects.filter(pk__in=drafted(teacher_client))
        assert Counter(chosen.values_list("level", flat=True)) == {"A1": 3, "A2": 2}
        # « Changer le choix » finds the same cards again.
        page = teacher_client.get(NEW, {"modifier": ""}).text
        assert f'value="{topics[0]}" checked' in page
        assert 'value="A2" checked' in page
        assert 'value="A2" checked' not in teacher_client.get(NEW).text

    def test_choices_that_give_nothing(
        self, teacher_client: Client, official: list[Question]
    ) -> None:
        assert "au moins un niveau ou un thème" in ask(teacher_client)
        page = ask(teacher_client, levels="B1", topics=official[0].topic_id)
        assert "Aucune question à ce niveau pour : Articles" in page
        assert "pas encore de question" in ask(teacher_client, levels="B1")
        assert "plus de question" in ask(teacher_client, topics="999999")
        assert "Nombre réduit à 2" in ask(teacher_client, levels="A2")
        # Without the script, « Tous les thèmes » may stay checked next to a topic.
        page = ask(teacher_client, all_topics="on", topics=official[0].topic_id)
        assert "A1 – Articles" in page

    def test_private_and_unpublished_questions_stay_out(
        self, teacher_client: Client, teacher: User, official: list[Question]
    ) -> None:
        private = make_question(
            teacher, private=True, status=Status.PUBLISHED, statement="Privée test"
        )
        waiting = make_question(teacher, statement="En attente test")
        ask(teacher_client, levels="A1", count="20")
        assert set(drafted(teacher_client)) == {question.pk for question in official[:6]}
        ids = [private.pk, waiting.pk, official[1].pk, official[0].pk, official[1].pk]
        quiz = services.save_draft(title="Quiz test", owner=teacher, question_ids=ids)
        saved = quiz.items.values_list("question_id", flat=True)
        assert list(saved) == [official[1].pk, official[0].pk]

    def test_archived_question_leaves_the_draft(
        self, teacher_client: Client, official: list[Question]
    ) -> None:
        ask(teacher_client, levels="A2")
        Question.objects.update(status=Status.ARCHIVED)
        page = teacher_client.get(REVIEW).text
        assert "Il ne reste aucune question" in page
        page = teacher_client.post(REVIEW, {"title": "x", "save": ""}, follow=True).text
        assert "Il ne reste aucune question dans ce quiz." in page
        assert not Quiz.objects.exists()

    def test_answers_count_in_the_daily_limit(
        self,
        teacher_client: Client,
        official: list[Question],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(bank, "ANSWERS_PER_TEACHER", RateLimit("test-cards", 5, 60))
        ask(teacher_client, levels="A1")
        first = drafted(teacher_client)[0]
        sent = {"title": "x", "replace": str(first)}
        assert teacher_client.post(REVIEW, sent).status_code == 429
        assert drafted(teacher_client)[0] == first
        assert teacher_client.post(NEW, {"levels": "A1", "count": "5"}).status_code == 429

    def test_pupils_never_reach_these_pages(self, client: Client) -> None:
        for name in ("new", "review_draft", "new_by_hand"):
            assert client.get(reverse(f"quizzes:{name}")).status_code == 302


@pytest.mark.django_db
class TestPracticeCards:
    def test_levels_and_topics(self, client: Client, official: list[Question]) -> None:
        page = client.get("/entrainement/").text
        assert "Je débute" in page and "?niveau=B1" in page
        page = client.get("/entrainement/", {"niveau": "A1"}).text
        assert "Grammaire" in page and "Vocabulaire" not in page
        assert "data-question-count" in page
        assert 'name="topic" value="" data-count="6" checked' in page
        topic: int = official[0].topic_id
        page = client.get("/entrainement/", {"niveau": "A1", "theme": str(topic)}).text
        assert f'value="{topic}" checked' in page
        # A topic without a question at this level leaves « Tous les thèmes » chosen.
        page = client.get("/entrainement/", {"niveau": "A2", "theme": str(topic)}).text
        assert 'name="topic" value="" data-count="2" checked' in page

    def test_topic_of_another_level_is_refused(
        self, client: Client, official: list[Question]
    ) -> None:
        data = {"niveau": "A2", "topic": official[0].topic_id, "count": "5"}
        assert "Choisis à nouveau" in client.post("/entrainement/", data).text

    def test_topic_with_two_levels_counts_both(self, official: list[Question]) -> None:
        Question.objects.filter(pk=official[0].pk).update(level="B1")
        tiles = {t.name: t for _, group in list_topic_tiles(["A1", "B1"]) for t in group}
        assert (tiles["Articles"].count, tiles["Articles"].levels) == (6, ("A1", "B1"))
        assert "Nourriture" not in tiles


@pytest.mark.django_db
def test_a_new_level_waits_for_its_questions(client: Client, teacher: User) -> None:
    page = client.get("/entrainement/").text
    assert "?niveau=B1" in page
    assert "?niveau=B2" not in page and "?niveau=C1" not in page
    question = make_question(teacher, status=Status.PUBLISHED)
    Question.objects.filter(pk=question.pk).update(level="B2")
    page = client.get("/entrainement/").text
    assert "?niveau=B2" in page and "?niveau=C1" not in page
