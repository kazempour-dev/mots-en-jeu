"""The public lessons: correct, complete, never taken from the question bank."""

import csv
import json
import re
from collections import Counter
from html import unescape
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client
from pytest_django import Settings

from apps.accounts.models import User
from apps.core.lessons import Lesson, all_lessons
from apps.questions.domain.cards import _DRAWN, _WRITTEN
from apps.questions.models import Status, Topic
from tests.factories import make_question

LESSONS = list(all_lessons().values())
BANK = settings.BASE_DIR / "content" / "questions"


def address(lesson: Lesson) -> str:
    return f"/apprendre/{lesson.level.lower()}/{lesson.slug}/"


def test_every_topic_has_its_lesson() -> None:
    assert Counter(lesson.topic for lesson in LESSONS) == Counter([*_DRAWN, *_WRITTEN])


@pytest.mark.parametrize("lesson", LESSONS, ids=lambda lesson: lesson.slug)
def test_a_lesson_is_complete(lesson: Lesson) -> None:
    assert len(lesson.intro) >= 3
    assert 3 <= len(lesson.examples) <= 5
    assert len(lesson.exercise) == 3
    for item in lesson.exercise:
        assert item.sentence.count("___") == 1
        assert item.choices.count(item.answer) == 1
        assert len(set(item.choices)) == 3
    assert lesson.mistake.wrong != lesson.mistake.right
    assert lesson.slug not in lesson.related
    assert all(other in all_lessons() for other in lesson.related)
    assert len(lesson.title) <= 65
    assert 80 <= len(lesson.description) <= 160
    for row in lesson.table.rows if lesson.table else []:
        assert len(row) == len(lesson.table.head if lesson.table else [])


def test_no_text_is_repeated() -> None:
    for texts in (
        [lesson.title for lesson in LESSONS],
        [lesson.description for lesson in LESSONS],
        [text for lesson in LESSONS for text in lesson.intro],
        [item.sentence for lesson in LESSONS for item in lesson.exercise],
    ):
        assert len(set(texts)) == len(texts)


@pytest.mark.skipif(not BANK.exists(), reason="The public copy has no question bank.")
def test_no_exercise_comes_from_the_question_bank() -> None:
    def words(text: str) -> str:
        return " ".join(re.findall(r"\w+", text.casefold()))

    official = set()
    for path in BANK.rglob("*.csv"):
        with Path(path).open(encoding="utf-8-sig") as file:
            for row in csv.DictReader(file, delimiter=";"):
                official |= {words(value) for value in row.values() if value and len(value) > 14}
    assert len(official) > 500
    texts = [i.sentence for lesson in LESSONS for i in lesson.exercise]
    texts += [i.sentence.replace("___", i.answer) for lesson in LESSONS for i in lesson.exercise]
    texts += [sentence for lesson in LESSONS for sentence, _ in lesson.examples]
    assert [text for text in texts if words(text) in official] == []


@pytest.mark.django_db
def test_a_lesson_for_people_and_search_engines(
    client: Client, teacher: User, settings: Settings
) -> None:
    settings.PUBLIC_BASE_URL = "https://site.example.test"
    topic = Topic.objects.get(name="Articles")
    make_question(teacher, status=Status.PUBLISHED, statement="Enonce officiel")
    page = unescape(client.get("/apprendre/a1/articles/").text)
    assert page.count("<h1") == 1
    assert "https://site.example.test/apprendre/a1/articles/" in page
    assert f"/entrainement/?niveau=A1&theme={topic.pk}" in page
    assert "Enonce officiel" not in page
    # The marks of schema.org repeat the visible path, nothing else.
    assert re.findall(r'itemprop="name"[^>]*>([^<]+)<', page) == ["Apprendre", "A1", "Articles"]
    assert re.findall(r'itemprop="position" content="(\d)"', page) == ["1", "2", "3"]
    assert "ld+json" not in page
    assert json.dumps("aggregateRating") not in page


@pytest.mark.django_db
def test_every_lesson_opens_and_the_others_do_not_exist(client: Client) -> None:
    for lesson in LESSONS:
        response = client.get(address(lesson))
        assert response.status_code == 200, lesson.slug
        assert "X-Robots-Tag" not in response.headers
        assert "**" not in response.text
    for url in ("a1/passe-compose/", "a1/inconnu/", "c2/", "A1/"):
        response = client.get(f"/apprendre/{url}")
        assert response.status_code == 404
        assert "X-Robots-Tag" in response.headers
