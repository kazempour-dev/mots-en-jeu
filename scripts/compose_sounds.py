"""Compose the music and the sounds of the big screen, in `static/sounds/`.

Everything is written here, note by note, and played by the small instruments below: there is no
recording and no sample of somebody else. The result is published under CC0 1.0.

It runs by hand, only when a sound changes, and needs numpy and ffmpeg:
    uv run --with numpy scripts/compose_sounds.py
"""

import subprocess
import wave
from pathlib import Path

import numpy as np

RATE = 44100
TARGET = Path(__file__).parent.parent / "static" / "sounds"
# Repeated before and after a loop: MP3 adds silence at both ends, and the player skips it.
MARGIN = 0.25
random = np.random.default_rng(7)

NAMES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def note(name):
    """`C4`, `Bb3` or `F#5` as a frequency."""
    value = NAMES[name[0]] + name.count("#") - name[1:].count("b")
    return 440 * 2 ** ((value + 12 * (int(name[-1]) + 1) - 69) / 12)


def times(length):
    return np.arange(int(length * RATE)) / RATE


def soften(sound, attack=0.004, release=0.02):
    a, r = int(attack * RATE), min(int(release * RATE), len(sound))
    sound[:a] *= np.linspace(0, 1, a)
    sound[-r:] *= np.linspace(1, 0, r)
    return sound


def low_pass(sound, frequency, slope=2):
    spectrum = np.fft.rfft(sound)
    bins = np.fft.rfftfreq(len(sound), 1 / RATE)
    return np.fft.irfft(spectrum / (1 + (bins / frequency) ** (2 * slope)), len(sound))


def high_pass(sound, frequency):
    return sound - low_pass(sound, frequency)


# Instruments: a frequency and a length in, one second of sound out.


def marimba(f, length=0.9):
    t = times(max(length, 0.5))
    bar = np.sin(2 * np.pi * f * t) * np.exp(-t * 5.5)
    bar += 0.28 * np.sin(2 * np.pi * f * 3.98 * t) * np.exp(-t * 16)
    bar += 0.07 * np.sin(2 * np.pi * f * 9.1 * t) * np.exp(-t * 34)
    return soften(bar, 0.002)


def vibraphone(f, length=1.6):
    t = times(max(length, 1.2) + 0.6)
    wave_ = np.sin(2 * np.pi * f * t) + 0.22 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t * 5)
    return soften(wave_ * np.exp(-t * 2) * (1 + 0.18 * np.sin(2 * np.pi * 4.6 * t)), 0.004, 0.2)


def piano(f, length=1.2):
    """An electric piano: a bell-like attack over a round tone."""
    t = times(length + 0.4)
    strike = 1.5 * np.exp(-t * 7) * np.sin(2 * np.pi * f * 2 * t)
    tone = np.sin(2 * np.pi * f * t + strike) + 0.35 * np.sin(2 * np.pi * f * 1.003 * t)
    return soften(tone * np.exp(-t * 1.9), 0.005, 0.35)


def pluck(f, length=1.0, bright=0.5):
    """A string, with the method of Karplus and Strong."""
    period = int(RATE / f)
    string = random.uniform(-1, 1, period)
    string = low_pass(string, 1200 + 6000 * bright, 1)
    total = int((length + 0.3) * RATE)
    out = np.empty(total)
    done = 0
    while done < total:
        part = min(period, total - done)
        out[done : done + part] = string[:part]
        string = 0.996 * 0.5 * (string + np.roll(string, 1))
        done += part
    return soften(out / (np.max(np.abs(out)) + 1e-9), 0.001, 0.25)


def bass(f, length=0.4):
    t = times(length + 0.08)
    tone = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) * np.exp(-t * 6)
    return soften(np.tanh(1.5 * tone) * np.exp(-t * 1.6), 0.006, 0.08)


def pad(f, length=3.0):
    t = times(length + 0.8)
    tone = sum(
        np.sin(2 * np.pi * f * detune * h * t + phase) / h**1.7
        for h in range(1, 6)
        for detune, phase in ((0.997, 0.4 * h), (1.0, 1.3 * h), (1.0035, 2.2 * h))
    )
    return soften(tone / 3, 0.5, 0.8)


def reed(f, length=0.5):
    """A round clarinet: odd harmonics, a slow vibrato and a breath."""
    t = times(length + 0.05)
    vibrato = 0.004 * np.sin(2 * np.pi * 5.2 * t) * np.minimum(1, t * 4)
    phase = 2 * np.pi * f * np.cumsum(1 + vibrato) / RATE
    tone = np.sin(phase) + 0.26 * np.sin(3 * phase) + 0.09 * np.sin(5 * phase)
    return soften(0.8 * tone, 0.03, 0.06)


def kick(length=0.3):
    t = times(length)
    return soften(np.sin(2 * np.pi * (48 * t + 9 * (1 - np.exp(-t * 32)))) * np.exp(-t * 13), 0.001)


def noise(length, decay, low, high):
    t = times(length)
    return soften(
        high_pass(low_pass(random.normal(0, 0.5, len(t)), high), low) * np.exp(-t * decay)
    )


def brush():
    return noise(0.22, 18, 900, 6000)


def snare():
    t = times(0.2)
    return 0.8 * noise(0.2, 20, 700, 7500) + 0.45 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 28)


def shaker():
    return soften(noise(0.09, 38, 5000, 12000), 0.012)


def snap():
    return noise(0.12, 46, 1400, 4200) * 1.7


def block(f=880):
    t = times(0.14)
    return soften(np.sin(2 * np.pi * f * t) * np.exp(-t * 42), 0.001)


class Track:
    """A mix with one bus that goes to the reverb. A loop wraps around its own end."""

    def __init__(self, seconds, *, is_loop=True):
        self.size = round(seconds * RATE)
        self.is_loop = is_loop
        self.dry = np.zeros(self.size)
        self.wet = np.zeros(self.size)

    def add(self, sound, at, level=1.0, room=0.25):
        start = round(at * RATE)
        places = np.arange(start, start + len(sound))
        if self.is_loop:
            places %= self.size
        else:
            places = places[places < self.size]
            sound = sound[: len(places)]
        np.add.at(self.dry, places, sound * level)
        np.add.at(self.wet, places, sound * level * room)

    def mix(self, *, room=1.4, top=9000):
        t = times(min(room * 2, self.size / RATE))
        echo = random.normal(0, 1, len(t)) * np.exp(-t * 6.5 / room)
        echo = np.pad(low_pass(echo, 4200), (0, self.size - len(t)))
        echo /= np.sqrt(np.sum(echo**2))
        # A product of spectra wraps around, which is exactly what a loop needs.
        wet = np.fft.irfft(np.fft.rfft(self.wet) * np.fft.rfft(echo), self.size)
        out = low_pass(high_pass(self.dry + wet, 35), top)
        return np.tanh(out / np.percentile(np.abs(out), 99.7) * 0.75)


class Score:
    """Adds notes by bar and beat, a little late or soft like a person."""

    def __init__(self, tempo, bars, *, swing=0.0, beats=4):
        self.beat = 60 / tempo
        self.beats = beats
        self.swing = swing
        self.track = Track(bars * beats * self.beat)

    def play(self, sound, bar, beat, level=1.0, room=0.25):
        half = beat % 1
        late = self.swing * self.beat if abs(half - 0.5) < 0.01 else 0
        human = random.uniform(-0.004, 0.007)
        at = (bar * self.beats + beat) * self.beat + late + human
        self.track.add(sound, max(at, 0), level * random.uniform(0.86, 1.08), room)

    def melody(self, instrument, bar, line, level, room=0.35, octave=0):
        """`line` is a text such as `E5:1 -:.5 G5:.5`: names and lengths in beats."""
        beat = 0.0
        for word in line.split():
            name, length = word.split(":")
            length = float(length)
            if name != "-":
                sound = instrument(note(name) * 2**octave, length * self.beat)
                self.play(sound, bar + int(beat // self.beats), beat % self.beats, level, room)
            beat += length
        if beat % self.beats:
            raise ValueError(f"A melody of {beat} beats does not fill its bars: {line}")


# Music of the lobby


def calm():
    """Café du matin: 84 beats a minute, electric piano, vibraphone and brushes."""
    s = Score(84, 24, swing=0.06)
    chords = {
        "F": ("F2", "A3 C4 E4 G4"), "E": ("E2", "G3 B3 D4 G4"), "D": ("D2", "F3 A3 C4 E4"),
        "G": ("G2", "F3 A3 B3 E4"), "C": ("C2", "E3 G3 B3 D4"), "A": ("A2", "G3 C4 E4 G4"),
        "B": ("Bb2", "D3 F3 A3 C4"),
    }  # fmt: skip
    for bar, name in enumerate("FEDGCADGFEDGCADGBAGCBAGC"):
        root, voices = chords[name]
        for n, voice in enumerate(voices.split()):
            s.play(piano(note(voice), 2.2 * s.beat), bar, 0.01 * n, 0.15, 0.4)
            s.play(piano(note(voice), 0.8 * s.beat), bar, 2.5 + 0.01 * n, 0.09, 0.4)
            s.play(pad(note(voice), 3.6 * s.beat), bar, 0, 0.028, 0.6)
        s.play(bass(note(root), 1.6 * s.beat), bar, 0, 0.42, 0.05)
        s.play(bass(note(root) * 1.5, 0.7 * s.beat), bar, 2.5, 0.25, 0.05)
        for beat in (1, 3):
            s.play(brush(), bar, beat, 0.2, 0.3)
        for beat in np.arange(0.5, 4, 1):
            s.play(shaker(), bar, beat, 0.11, 0.2)
        if bar >= 8:
            for n, beat in enumerate(np.arange(0, 4, 0.5)):
                voice = voices.split()[(0, 2, 1, 3)[n % 4]]
                s.play(pluck(note(voice) * 2, 0.5, 0.25), bar, beat, 0.075, 0.5)
    first = (
        "-:1 C5:.5 E5:.5 G5:1.5 E5:.5  D5:1.5 B4:.5 G4:2  -:1 A4:.5 C5:.5 E5:1.5 F5:.5  E5:1 D5:3 "
        "-:1 E5:.5 G5:.5 B5:1.5 G5:.5  A5:1 G5:.5 E5:.5 C5:2  -:.5 F5:.5 E5:.5 D5:.5 C5:1 A4:1  B4:4"
    )
    s.melody(vibraphone, 0, first, 0.17, 0.5)
    s.melody(vibraphone, 8, first, 0.17, 0.5)
    second = (
        "D5:1.5 F5:.5 A5:2  G5:1.5 E5:.5 C5:2  B4:1 D5:1 E5:1 F5:1  E5:4 "
        "D5:1.5 F5:.5 A5:2  C6:1.5 A5:.5 G5:2  F5:1 E5:1 D5:1 B4:1  C5:4"
    )
    s.melody(vibraphone, 16, second, 0.17, 0.5)
    return s.track.mix(room=1.8, top=8000)


def energetic():
    """En route: 118 beats a minute, plucked strings over a steady beat."""
    s = Score(118, 32)
    chords = {
        "D": ("D2", "F#4 A4 D5"), "A": ("A2", "E4 A4 C#5"), "B": ("B2", "F#4 B4 D5"),
        "G": ("G2", "G4 B4 D5"), "E": ("E2", "G4 B4 E5"),
    }  # fmt: skip
    for bar, name in enumerate("DAGGBAGADAGGBAGAGDEAGDEADAGGBAGA"):
        root, voices = chords[name]
        is_light = 16 <= bar < 20
        for beat in range(4):
            if not is_light:
                s.play(kick(), bar, beat, 0.55, 0.05)
            s.play(shaker(), bar, beat + 0.5, 0.2, 0.15)
            s.play(shaker(), bar, beat + 0.25, 0.08, 0.15)
            s.play(shaker(), bar, beat + 0.75, 0.1, 0.15)
        for beat in (1, 3):
            s.play(snare(), bar, beat, 0.2 if is_light else 0.3, 0.3)
        for beat, up in ((0, 1), (0.75, 1), (1.5, 2), (2, 1), (2.75, 1.5), (3.5, 2)):
            s.play(bass(note(root) * up, 0.4 * s.beat), bar, beat, 0.42, 0.03)
        for beat in (0.5, 1, 1.75, 2.5, 3, 3.75):
            for n, voice in enumerate(voices.split()):
                s.play(pluck(note(voice), 0.25, 0.75), bar, beat + 0.012 * n, 0.12, 0.3)
        for voice in voices.split():
            s.play(pad(note(voice) / 2, 3.4 * s.beat), bar, 0, 0.02, 0.5)
    first = (
        "F#5:.75 A5:.75 D6:1 A5:.5 F#5:1  E5:.75 A5:.75 C#6:1 -:1.5 "
        "B5:.75 A5:.75 G5:1 A5:.5 B5:1  D6:1.5 B5:.5 A5:2 "
        "F#5:.75 B5:.75 D6:1 B5:.5 F#5:1  E5:.75 A5:.75 E6:1 C#6:1.5 "
        "D6:.75 B5:.75 G5:1 B5:.5 D6:1  C#6:1.5 B5:.5 A5:2"
    )
    for bar in (0, 8, 24):
        s.melody(marimba, bar, first, 0.27, 0.35)
    s.melody(piano, 24, first, 0.09, 0.4, octave=-1)
    second = (
        "B5:2 D6:2  A5:3 F#5:1  G5:1.5 B5:.5 E6:2  C#6:4 "
        "B5:1 A5:1 G5:1 D6:1  A5:1.5 F#5:.5 D5:2  E5:1 G5:1 B5:1 E6:1  C#6:2 A5:2"
    )
    s.melody(piano, 16, second, 0.17, 0.5)
    return s.track.mix(room=1.1, top=10500)


def playful():
    """Petit vélo: 104 beats a minute with a swing, clarinet, pizzicato and snapping fingers."""
    s = Score(104, 28, swing=0.16)
    chords = {
        "C": ("C3", "G3", "E4 G4"), "a": ("A2", "E3", "C4 E4"), "d": ("D3", "A2", "F4 A4"),
        "G": ("G2", "D3", "F4 B4"), "F": ("F2", "C3", "A4 C5"), "f": ("F2", "C3", "Ab4 C5"),
        "D": ("D3", "A2", "F#4 C5"),
    }  # fmt: skip
    for bar, name in enumerate("CadGCadGFfCaDGCGCadGFfCadGCG"):
        root, fifth, voices = chords[name]
        for beat, low in ((0, root), (2, fifth)):
            s.play(pluck(note(low), 0.4, 0.2), bar, beat, 0.5, 0.2)
            s.play(bass(note(low), 0.35 * s.beat), bar, beat, 0.2, 0.05)
        for beat in (1, 3):
            for voice in voices.split():
                s.play(pluck(note(voice), 0.2, 0.5), bar, beat, 0.2, 0.3)
            s.play(snap(), bar, beat, 0.2, 0.4)
        for beat in (0.5, 1.5, 2.5, 3.5):
            s.play(shaker(), bar, beat, 0.12, 0.2)
        if bar % 4 == 3:
            for beat, f in ((3, 1050), (3.5, 780)):
                s.play(block(f), bar, beat, 0.16, 0.4)
    first = (
        "G4:.5 C5:.5 E5:1 G5:.5 E5:.5 C5:1  A4:.5 C5:.5 E5:1 -:.5 D5:.5 C5:1 "
        "F5:.5 E5:.5 D5:1 A4:.5 D5:.5 F5:1  E5:.5 D5:.5 B4:1 G4:2 "
    )
    answer = (
        "G4:.5 C5:.5 E5:1 G5:.5 E5:.5 C5:1  A5:.5 G5:.5 E5:1 -:.5 D5:.5 C5:1 "
        "D5:.5 E5:.5 F5:1 A5:.5 F5:.5 D5:1  G5:1 F5:.5 D5:.5 B4:2 "
    )
    bridge = "A5:1.5 G5:.5 F5:1 C5:1  Ab5:1.5 G5:.5 F5:1 C5:1  E5:.5 G5:.5 C6:1 G5:1 E5:1  A5:1 E5:1 C5:2 "
    turn = "F#5:.5 A5:.5 C6:1 A5:.5 F#5:.5 D5:1  G5:.5 F5:.5 D5:1 B4:1 G4:1  C5:1 E5:1 G5:2  -:4"
    end = "D5:.5 F5:.5 A5:1 F5:1 D5:1  B4:.5 D5:.5 F5:1 G5:2  E5:1 C5:.5 E5:.5 C5:2  -:4"
    s.melody(reed, 0, first, 0.14, 0.4)
    s.melody(reed, 4, answer, 0.14, 0.4)
    s.melody(marimba, 8, bridge, 0.3, 0.4)
    s.melody(marimba, 12, turn, 0.3, 0.4)
    s.melody(marimba, 16, first, 0.3, 0.4)
    s.melody(reed, 16, first, 0.07, 0.4, octave=-1)
    s.melody(reed, 20, bridge, 0.13, 0.4)
    s.melody(marimba, 24, end, 0.3, 0.4)
    return s.track.mix(room=0.9, top=9500)


# Music of the questions: few notes and no melody, so that the class can read.


def reflection():
    """Réflexion: a slow clock and a soft marimba."""
    s = Score(92, 12)
    for bar, voices in enumerate(
        ["A3 C4 E4", "A3 C4 E4", "F3 A3 E4", "F3 A3 E4", "D3 F3 C4", "D3 F3 C4", "E3 G3 D4", "E3 G#3 D4",
         "A3 C4 E4", "F3 A3 E4", "D3 F3 C4", "E3 G#3 D4"]
    ):  # fmt: skip
        names = voices.split()
        s.play(bass(note(names[0]) / 2, 2 * s.beat), bar, 0, 0.32, 0.1)
        for n, beat in enumerate(np.arange(0, 4, 0.5)):
            level = 0.24 if beat % 2 == 0 else 0.15
            s.play(marimba(note(names[(0, 1, 2, 1)[n % 4]]) * 2), bar, beat, level, 0.45)
        for beat in range(4):
            s.play(block(1250 if beat % 2 else 940), bar, beat, 0.05, 0.4)
        for name in names:
            s.play(pad(note(name), 3.5 * s.beat), bar, 0, 0.04, 0.6)
    return s.track.mix(room=1.6, top=7500)


def thread():
    """Fil d'idées: plucked strings that turn around one chord."""
    s = Score(108, 16)
    for bar, voices in enumerate(
        ["E3 B3 E4 G4", "C3 G3 E4 G4", "D3 A3 D4 F#4", "B2 F#3 D4 F#4"] * 4
    ):
        names = voices.split()
        for n, beat in enumerate((0, 0.75, 1.5, 2, 2.75, 3.5)):
            s.play(pluck(note(names[(0, 2, 3, 1, 3, 2)[n]]), 0.7, 0.4), bar, beat, 0.24, 0.4)
        s.play(bass(note(names[0]) / 2, 1.2 * s.beat), bar, 0, 0.32, 0.05)
        s.play(bass(note(names[0]) / 2, 0.6 * s.beat), bar, 2.5, 0.2, 0.05)
        for beat in np.arange(0, 4, 0.5):
            s.play(shaker(), bar, beat, 0.12 if beat % 1 else 0.07, 0.2)
        if bar >= 8:
            s.play(snap(), bar, 2, 0.1, 0.5)
        if bar % 4 == 3:
            s.play(vibraphone(note("B4")), bar, 2, 0.07, 0.6)
    return s.track.mix(room=1.2, top=8500)


def cat():
    """À pas de chat: a walking bass, snapping fingers and a few chords."""
    s = Score(100, 12, swing=0.16)
    walks = ["D2 F2 A2 C3", "B2 A2 G2 F2", "G2 Bb2 D3 F3", "A2 G2 E2 C#2"] * 3
    chords = ["F4 A4 C5", "F4 A4 C5", "F4 Bb4 D5", "G4 C#5 E5"] * 3
    for bar, (walk, chord) in enumerate(zip(walks, chords, strict=True)):
        for beat, name in enumerate(walk.split()):
            s.play(pluck(note(name) * 2, 0.5, 0.12), bar, beat, 0.4, 0.15)
            s.play(bass(note(name), 0.6 * s.beat), bar, beat, 0.22, 0.05)
        for beat in (1, 3):
            s.play(snap(), bar, beat, 0.18, 0.4)
        for beat in (0.5, 1.5, 2.5, 3.5):
            s.play(shaker(), bar, beat, 0.07, 0.2)
        for name in chord.split():
            s.play(piano(note(name), 0.35), bar, 1.5, 0.07, 0.5)
            if bar % 2:
                s.play(piano(note(name), 0.35), bar, 3.5, 0.055, 0.5)
    return s.track.mix(room=1.1, top=8500)


# Short sounds


def effect(seconds, parts, *, room=0.9, level=1.0, top=9500):
    track = Track(seconds, is_loop=False)
    for sound, at, loudness in parts:
        track.add(sound, at, loudness, 0.3)
    size = track.size
    # Without this silence the reverb of the end would come back at the beginning.
    track.dry, track.wet = (np.pad(bus, (0, size)) for bus in (track.dry, track.wet))
    track.size = 2 * size
    return soften(track.mix(room=room, top=top)[:size] * level, 0.001, 0.12)


def chime(names, step, instrument=marimba, level=0.5, length=0.9):
    return [
        (instrument(note(name), length), n * step, level) for n, name in enumerate(names.split())
    ]


def tension():
    """The last five seconds: a heart that hurries, above any music."""
    parts, at, gap = [], 0.0, 0.62
    while at < 4.9:
        strength = 0.25 + 0.06 * at
        parts += [(kick(), at, strength), (kick(), at + 0.16, strength * 0.6)]
        parts += [
            (block(1500), at, 0.06 + 0.022 * at),
            (block(1130), at + gap / 2, 0.04 + 0.015 * at),
        ]
        at += gap
        gap = max(0.3, gap * 0.94)
    t = times(5)
    breath = random.normal(0, 0.5, len(t)) * (t / 5) ** 2.5
    parts.append((soften(high_pass(low_pass(breath, 3200), 500), 0.01, 0.1), 0, 0.22))
    return effect(5.1, parts)


def suspense():
    parts = [(kick(0.2), n * 0.075, 0.1 + 0.022 * n) for n in range(16)]
    parts += [(brush(), n * 0.075, 0.06 + 0.012 * n) for n in range(16)]
    return effect(1.25, parts, level=0.85)


EFFECTS = {
    "compte": lambda: effect(0.5, [(marimba(note("F4"), 0.5), 0, 0.6), (block(700), 0, 0.2)], level=0.8),
    "depart": lambda: effect(0.9, chime("F5 C6", 0.09), level=0.85),
    "tension": tension,
    "suspense": suspense,
    "juste": lambda: effect(1.6, chime("C5 E5 G5 C6", 0.085)
                            + [(vibraphone(note(n)), 0.34, 0.2) for n in ("E5", "G5", "C6")]),
    "faux": lambda: effect(1.1, chime("G4 E4", 0.2, piano, 0.4, 0.5), level=0.65, top=4500),
    "classement": lambda: effect(1.0, chime("G4 A4 C5 D5 E5 G5", 0.06, pluck, 0.4, 0.3), level=0.75),
    "serie": lambda: effect(1.4, chime("E5 G5 A5 C6 E6", 0.07, marimba, 0.45), level=0.85),
    "marche-3": lambda: effect(1.2, [(kick(), 0, 0.6), *chime("C4 E4 G4", 0.03, piano, 0.3)]),
    "marche-2": lambda: effect(1.2, [(kick(), 0, 0.6), *chime("F4 A4 C5", 0.03, piano, 0.3)]),
    "marche-1": lambda: effect(1.4, [(kick(), 0, 0.7), *chime("G4 B4 D5 G5", 0.03, piano, 0.3)]),
    "podium": lambda: effect(
        3.6,
        [
            *[(marimba(note(n), 0.8), at, 0.5) for n, at in
              (("G4", 0), ("C5", 0.16), ("E5", 0.32), ("G5", 0.48), ("E5", 0.8), ("G5", 0.96), ("C6", 1.12))],
            *[(piano(note(n), 1.8), 1.12, 0.22) for n in ("C4", "E4", "G4", "C5")],
            *[(piano(note(n), 0.5), 0.8, 0.2) for n in ("F4", "A4", "C5")],
            *[(vibraphone(note(n), 1.6), 1.12, 0.14) for n in ("G5", "C6", "E6")],
            (kick(), 0, 0.5), (kick(), 0.8, 0.5), (kick(), 1.12, 0.7), (snare(), 1.12, 0.25),
        ],
        room=1.6,
    ),
    "objectif": lambda: effect(
        2.6,
        chime("C5 D5 E5 G5 A5 C6 D6 E6", 0.07, marimba, 0.4)
        + [(vibraphone(note(n), 1.4), 0.62, 0.16) for n in ("C5", "G5", "E6")]
        + [(pad(note(n), 1.0), 0.4, 0.06) for n in ("C4", "G4", "E5")],
        room=1.5,
    ),
}  # fmt: skip
LOOPS = {
    "attente-calme": calm,
    "attente-energique": energetic,
    "attente-joueuse": playful,
    "question-reflexion": reflection,
    "question-fil": thread,
    "question-chat": cat,
}


def loudness(sound):
    """The average power of what is not silent."""
    blocks = sound[: len(sound) // 4410 * 4410].reshape(-1, 4410)
    power = np.sqrt(np.mean(blocks**2, axis=1))
    return np.sqrt(np.mean(power[power > power.max() * 0.1] ** 2))


def save(name, sound, rate):
    TARGET.mkdir(exist_ok=True)
    draft = TARGET / f"{name}.wav"
    with wave.open(str(draft), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes((np.clip(sound, -0.98, 0.98) * 32767).astype("<i2").tobytes())
    command = ["ffmpeg", "-y", "-loglevel", "error", "-i", draft, "-codec:a", "libmp3lame"]
    tags = ["-metadata", "artist=Mots en jeu", "-metadata", "copyright=CC0 1.0"]
    subprocess.run([*command, "-b:a", rate, *tags, TARGET / f"{name}.mp3"], check=True)
    draft.unlink()


def main():
    for name, compose in LOOPS.items():
        sound = compose()
        # The same strength for each track, so that the volume never has to change.
        sound *= (0.17 if name.startswith("attente") else 0.13) / loudness(sound)
        edge = int(MARGIN * RATE)
        save(name, np.concatenate([sound[-edge:], sound, sound[:edge]]), "64k")
        print(f"{name}: {len(sound) / RATE:.4f} s, peak {np.max(np.abs(sound)):.2f}")
    for name, compose in EFFECTS.items():
        sound = compose()
        save(name, sound * 0.8 / max(1, np.max(np.abs(sound))), "80k")
        print(f"{name}: {len(sound) / RATE:.2f} s")


if __name__ == "__main__":
    main()
