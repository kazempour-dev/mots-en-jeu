"""The public lessons of the topics, one file for each level in `content/lessons`.

They are written for the site and never copied from the question bank, so everybody may read them.
"""

import tomllib
from dataclasses import dataclass
from functools import cache
from typing import Any

from django.conf import settings

from apps.core.wording import keep_signs_together

FOLDER = settings.BASE_DIR / "content" / "lessons"


@dataclass(frozen=True)
class Table:
    caption: str
    head: list[str]
    rows: list[list[str]]


@dataclass(frozen=True)
class Mistake:
    wrong: str
    right: str
    why: str


@dataclass(frozen=True)
class Exercise:
    sentence: str
    choices: list[str]
    answer: str
    why: str


@dataclass(frozen=True)
class Lesson:
    level: str
    topic: str
    slug: str
    title: str
    description: str
    intro: list[str]
    # A sentence, and the reason why it is written like this.
    examples: list[list[str]]
    mistake: Mistake
    exercise: list[Exercise]
    related: list[str]
    table: Table | None = None


@cache
def all_lessons() -> dict[str, Lesson]:
    """By address, in the order of the files. The text changes only with the code."""
    lessons = (
        _read(level=path.stem.upper(), **values)
        for path in sorted(FOLDER.glob("*.toml"))
        for values in tomllib.loads(path.read_text())["lesson"]
    )
    return {lesson.slug: lesson for lesson in lessons}


def lessons_of(level: str) -> list[Lesson]:
    return [lesson for lesson in all_lessons().values() if lesson.level == level]


def _typeset(value: Any) -> Any:
    """The spaces of French printing, in every text of a lesson."""
    if isinstance(value, str):
        return keep_signs_together(value)
    if isinstance(value, list):
        return [_typeset(item) for item in value]
    if isinstance(value, dict):
        return {key: _typeset(item) for key, item in value.items()}
    return value


def _read(**values: Any) -> Lesson:
    values = _typeset(values)
    values["mistake"] = Mistake(**values["mistake"])
    values["exercise"] = [Exercise(**item) for item in values["exercise"]]
    if table := values.get("table"):
        values["table"] = Table(**table)
    return Lesson(**values)
