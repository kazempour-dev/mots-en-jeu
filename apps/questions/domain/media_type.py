"""Recognise audio files by their first bytes, whatever their name says."""


def detect_audio(data: bytes) -> str | None:
    """Return the file extension of a supported format."""
    if data.startswith(b"ID3") or _is_mp3_frame(data):
        return "mp3"
    if data.startswith(b"OggS"):
        return "ogg"
    if data[4:8] == b"ftyp" and data[8:11] in (b"M4A", b"mp4", b"iso"):
        return "m4a"
    return None


def _is_mp3_frame(data: bytes) -> bool:
    # Eleven synchronisation bits, then the two bits of "layer III".
    return len(data) > 2 and data[0] == 0xFF and data[1] & 0xE6 == 0xE2
