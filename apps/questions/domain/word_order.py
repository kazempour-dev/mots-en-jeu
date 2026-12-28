"""Shuffled words of an `ordre` question."""

from collections.abc import Callable, Sequence


def shuffle_words(words: Sequence[str], shuffle: Callable[[list[str]], None]) -> list[str]:
    """Shuffle until the sentence is no longer in the right order."""
    if len(set(words)) < 2:
        raise ValueError("These words have only one possible order.")
    shuffled = list(words)
    while shuffled == list(words):
        shuffle(shuffled)
    return shuffled


def arrange(shuffled: Sequence[str], places: Sequence[int]) -> list[str] | None:
    """Return the words in the chosen order, or None unless each word is used once.

    A place is the position of a word in the shuffled list, starting at 1.
    """
    if sorted(places) != list(range(1, len(shuffled) + 1)):
        return None
    return [shuffled[place - 1] for place in places]
