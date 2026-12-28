"""Decode a sound and write it again, as a program of its own.

Only what a listener hears survives: names, comments, covers and anything hidden are lost. A file
made to break the decoder can at worst stop this small process, which has little time and memory.
"""

import io
import resource
import sys

import av
from av.error import FFmpegError

MAX_SECONDS = 180
MAX_MEMORY = 1024 * 1024 * 1024
BIT_RATE = 96_000
SAMPLE_RATE = 44_100
FORMATS = {"mp3": "mp3", "ogg": "ogg", "m4a": "mov"}
CODECS = {"mp3", "mp3float", "vorbis", "opus", "aac"}

TOO_LONG = 3
NOT_AUDIO = 4


def convert(data: bytes, container: str) -> bytes:
    output = io.BytesIO()
    with (
        av.open(io.BytesIO(data), mode="r", format=FORMATS[container]) as source,
        av.open(output, mode="w", format="mp3", options={"write_xing": "0"}) as target,
    ):
        sound = source.streams.audio[0]
        if sound.codec_context.name not in CODECS:
            raise ValueError("codec")
        written = target.add_stream("libmp3lame", rate=SAMPLE_RATE, layout="mono")
        written.bit_rate = BIT_RATE
        resampler = av.AudioResampler(format="fltp", layout="mono", rate=SAMPLE_RATE)
        samples = 0
        for frame in source.decode(sound):
            for part in resampler.resample(frame):
                samples += part.samples
                if samples > MAX_SECONDS * SAMPLE_RATE:
                    sys.exit(TOO_LONG)
                part.pts = None
                target.mux(written.encode(part))
        if not samples:
            raise ValueError("silent")
        target.mux(written.encode(None))
    return output.getvalue()


def main() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (MAX_MEMORY, MAX_MEMORY))
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    try:
        result = convert(sys.stdin.buffer.read(), sys.argv[1])
    except (FFmpegError, ValueError, IndexError, MemoryError):
        sys.exit(NOT_AUDIO)
    sys.stdout.buffer.write(result)


if __name__ == "__main__":
    main()
