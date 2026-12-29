"""The sentences of the card at the end of a game or of a practice."""

import re

import pytest

from apps.core.praise import (
    SENTENCES,
    Group,
    choose_group,
    choose_sentence,
    harder_level,
    is_good_result,
    next_step,
)


@pytest.mark.parametrize("group", list(Group))
def test_the_sentences_are_varied_short_and_kind(group: Group) -> None:
    sentences = SENTENCES[group]
    assert len(set(sentences)) >= 12
    for sentence in sentences:
        assert len(sentence.split()) <= 18
        # Pupils read « tu ». Nothing about a bad place.
        assert not re.search(r"\b(vous avez|votre|dernier|dernière|perdu|mauvais)\b", sentence)


def test_the_group() -> None:
    assert choose_group(right=0, played=5, place=3, score=10) == Group.WINNER
    assert choose_group(right=0, played=5, place=1, score=0) == Group.WARM
    assert choose_group(right=4, played=5, place=4, score=10) == Group.GOOD
    assert choose_group(right=3, played=4) == Group.WARM
    assert not is_good_result(0, 0)


def test_the_same_sentence_after_a_refresh() -> None:
    assert choose_sentence(Group.GOOD, 7) == choose_sentence(Group.GOOD, 7)
    assert choose_sentence(Group.GOOD, 7) != choose_sentence(Group.GOOD, 8)


def test_the_next_step() -> None:
    assert harder_level("A1", {"A1", "B1"}) == "B1"
    assert harder_level("B1", {"A1", "B1"}) == ""
    assert harder_level("", {"A1"}) == ""
    assert "niveau A2" in next_step(Group.GOOD, topic="Santé", harder_level="A2")
    assert "Santé" in next_step(Group.WARM, topic="Santé", harder_level="A2")
    assert next_step(Group.WARM)
    assert next_step(Group.WINNER)
