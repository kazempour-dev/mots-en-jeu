"""Colours of the topics."""

from zlib import crc32

# As many as in `static/css/show.css`.
THEME_COUNT = 8


def theme_of(topic_name: str) -> int:
    """The colour family of a topic: always the same one, without anything to configure."""
    return crc32(topic_name.encode()) % THEME_COUNT
