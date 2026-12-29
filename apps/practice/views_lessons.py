"""« Apprendre »: a short public lesson for each topic, for visitors and for search engines."""

from dataclasses import dataclass

from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_safe

from apps.core.lessons import all_lessons, lessons_of
from apps.core.public_pages import PublicPage
from apps.practice.selectors import find_topic
from apps.questions.domain.cards import LEVEL_CARDS, LevelCard, TopicCard, find_card


@dataclass(frozen=True)
class LessonTile:
    """What `components/topic_card.html` shows."""

    slug: str
    name: str
    card: TopicCard
    text: str = ""


@login_not_required
@require_safe
def lesson_list(request: HttpRequest) -> HttpResponse:
    levels = [(card, _tiles(card.level)) for card in LEVEL_CARDS]
    return render(request, "practice/lessons.html", {"levels": levels})


@login_not_required
@require_safe
def level_lessons(request: HttpRequest, level: str) -> HttpResponse:
    card = _find_level(level)
    context = {
        "level": card,
        "lessons": _tiles(card.level, with_text=True),
        "public_page": PublicPage(
            f"Leçons de français {card.level} : {card.title.lower()}",
            f"Toutes les leçons du niveau {card.level} : une explication courte, des exemples, "
            "une erreur fréquente et un mini-exercice corrigé pour chaque thème.",
            is_indexed=True,
        ),
        "trail": [_first_step(), (card.level, "")],
    }
    return render(request, "practice/level_lessons.html", context)


@login_not_required
@require_safe
def lesson(request: HttpRequest, level: str, slug: str) -> HttpResponse:
    card = _find_level(level)
    lessons = all_lessons()
    found = lessons.get(slug)
    if found is None or found.level != card.level:
        raise Http404
    context = {
        "level": card,
        "lesson": found,
        "topic": find_topic(found.topic, card.level),
        "related": [lessons[other] for other in found.related],
        "public_page": PublicPage(found.title, found.description, is_indexed=True),
        "trail": [
            _first_step(),
            (card.level, reverse("practice:level_lessons", args=[level])),
            (found.topic, ""),
        ],
    }
    return render(request, "practice/lesson.html", context)


def _tiles(level: str, *, with_text: bool = False) -> list[LessonTile]:
    return [
        LessonTile(
            slug=one.slug,
            name=one.topic,
            card=find_card(one.topic),
            text=one.description if with_text else "",
        )
        for one in lessons_of(level)
    ]


def _first_step() -> tuple[str, str]:
    return "Apprendre", reverse("practice:lessons")


def _find_level(level: str) -> LevelCard:
    for card in LEVEL_CARDS:
        if card.level.lower() == level and lessons_of(card.level):
            return card
    raise Http404
