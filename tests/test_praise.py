"""The sentences of the card at the end of a game or of a practice."""

import re

import pytest

from apps.core.praise import (
    SENTENCES,
    Group,
    Tone,
    all_right,
    choose_group,
    choose_sentence,
    choose_title,
    choose_tone,
    harder_level,
    is_good_result,
    next_step,
)


@pytest.mark.parametrize("tone", list(Tone))
def test_the_sentences_are_varied_short_and_kind(tone: Tone) -> None:
    sentences = SENTENCES[tone]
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


def tone_of(right: int, played: int, answered: int | None = None, place: int = 0) -> Tone:
    group = choose_group(right=right, played=played, place=place, score=10)
    count = played if answered is None else answered
    return choose_tone(group, right=right, played=played, answered=count)


def test_the_tone() -> None:
    assert tone_of(5, 5) == tone_of(20, 20) == Tone.PERFECT
    assert tone_of(4, 5) == Tone.GOOD
    assert tone_of(3, 5) == Tone.WARM
    assert tone_of(4, 4) == tone_of(0, 1) == Tone.SHORT
    # Ten questions in the game, but only two answers.
    assert tone_of(2, 10, answered=2) == Tone.SHORT
    assert tone_of(5, 5, place=1) == Tone.WINNER
    assert tone_of(3, 3, place=1) == Tone.SHORT_WINNER


def test_every_sentence_is_true_for_its_result() -> None:
    assert not any(re.search("[Pp]resque", text) for text in SENTENCES[Tone.PERFECT])
    perfect = re.compile("sans-faute|parfait|aucune erreur|[Zz]éro faute", re.IGNORECASE)
    for tone in set(Tone) - {Tone.PERFECT}:
        assert not any(perfect.search(text) for text in SENTENCES[tone])
    for tone in (Tone.SHORT, Tone.SHORT_WINNER):
        for text in SENTENCES[tone]:
            assert len(text.split()) <= 10
            assert not re.search("travail|efforts|maîtris|fruits|règles", text)


def test_modest_words_after_a_few_answers() -> None:
    assert choose_title(Tone.SHORT, Group.GOOD) == "Bon début\N{NO-BREAK SPACE}!"
    assert choose_title(Tone.PERFECT, Group.GOOD) == "Très beau résultat\N{NO-BREAK SPACE}!"
    assert choose_title(Tone.SHORT, Group.WARM) == "Merci d'avoir joué\N{NO-BREAK SPACE}!"
    assert all_right(1) == "Ta réponse est juste."
    assert all_right(4) == "Tes 4 réponses sont justes."
    assert all_right(5) == "Tu as tout réussi\N{NO-BREAK SPACE}!"


def test_the_same_sentence_after_a_refresh() -> None:
    assert choose_sentence(Tone.GOOD, 7) == choose_sentence(Tone.GOOD, 7)
    assert choose_sentence(Tone.GOOD, 7) != choose_sentence(Tone.GOOD, 8)


def test_the_harder_level() -> None:
    assert harder_level("A1", {"A1", "B1"}) == "B1"
    assert harder_level("B1", {"A1", "B1"}) == ""
    assert harder_level("", {"A1"}) == ""


@pytest.mark.parametrize(
    ("group", "right", "played", "topic", "harder", "expected"),
    [
        (Group.GOOD, 10, 10, "", "A2", "niveau A2"),
        # After a few answers, a full round comes before a harder level.
        (Group.GOOD, 2, 2, "", "A2", "5 questions à la suite."),
        (Group.WARM, 1, 3, "Santé", "A2", "5 questions à la suite sur « Santé »."),
        (Group.WARM, 2, 10, "Santé", "A2", "quelques questions sur « Santé »"),
        (Group.WARM, 2, 10, "", "", "quelques questions d'entraînement"),
        (Group.GOOD, 9, 10, "Santé", "", "tout juste sur « Santé »"),
        # A longer round after a round without a mistake, otherwise the same one.
        (Group.GOOD, 5, 5, "", "", "10 questions sans aucune erreur"),
        (Group.GOOD, 20, 20, "", "", "30 questions sans aucune erreur"),
        (Group.GOOD, 100, 100, "", "", "un autre sans-faute"),
        (Group.WINNER, 11, 12, "", "", "12 questions sans aucune erreur"),
    ],
)
def test_the_next_step(
    group: Group, right: int, played: int, topic: str, harder: str, expected: str
) -> None:
    found = next_step(group, right=right, played=played, topic=topic, harder_level=harder)
    assert expected in found.replace("\N{NO-BREAK SPACE}", " ")
