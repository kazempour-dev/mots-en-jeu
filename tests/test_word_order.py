import random

import pytest

from apps.questions.domain.checking import check_order
from apps.questions.domain.drafts import MAX_WORDS, Kind, QuestionDraft, validate_draft
from apps.questions.domain.word_order import arrange, shuffle_words

WORDS = ["Je", "suis", "là"]


def test_shuffled_words_are_never_in_the_right_order() -> None:
    for seed in range(50):
        shuffled = shuffle_words(WORDS, random.Random(seed).shuffle)
        assert shuffled != WORDS
        assert sorted(shuffled) == sorted(WORDS)


def test_identical_words_cannot_be_shuffled() -> None:
    with pytest.raises(ValueError, match="only one possible order"):
        shuffle_words(["le", "le"], random.shuffle)


@pytest.mark.parametrize("places", [[], [1, 2], [1, 2, 2], [0, 1, 2], [1, 2, 4], [1, 2, 3, 3]])
def test_every_word_is_used_once(places: list[int]) -> None:
    assert arrange(WORDS, places) is None


def test_check_order() -> None:
    assert arrange(["là", "Je", "suis"], [2, 3, 1]) == WORDS
    assert check_order(WORDS, WORDS) == 1
    assert check_order(["suis", "Je", "là"], WORDS) == 0
    # Two identical words can be swapped, because they are compared by text.
    twice = ["le", "chat", "et", "le", "chien"]
    shuffled = ["le", "le", "chat", "chien", "et"]
    for places in ([1, 3, 5, 2, 4], [2, 3, 5, 1, 4]):
        assert check_order(arrange(shuffled, places) or [], twice) == 1


def test_a_sentence_has_a_maximum_length() -> None:
    words = tuple(str(n) for n in range(MAX_WORDS + 1))
    errors = validate_draft(QuestionDraft(kind=Kind.ORDRE, statement="Test", answers=words))
    assert [error.message for error in errors] == ["Maximum 30 mots."]
