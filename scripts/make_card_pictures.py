"""Draw the pictures of the cards for levels and topics: original vector drawings, one style.

Young adults in everyday situations, flat shapes, the colours of the site. No outside drawing.
    docker compose run --rm tools python scripts/make_card_pictures.py
"""

from pathlib import Path

FOLDER = Path("static/img/cartes")

DEEP, PETROL, LINE, MIST = "#07434c", "#0b5c68", "#8fbcc2", "#cfe3e3"
YELLOW, CORAL, PAPER, INK = "#ffc83a", "#ee8f78", "#f8f6f1", "#1f1b2e"
SAND, LEAF, WOOD = "#f3dfc1", "#3d8069", "#b9794a"
# Skin, with the shade used under the chin and for the nose.
PORCELAIN, OLIVE, GOLDEN, BROWN, DARK = (
    ("#f3c9ab", "#dba382"),
    ("#dfa97f", "#c08657"),
    ("#c98b5e", "#a86c42"),
    ("#94603d", "#744729"),
    ("#6a4330", "#4e2f20"),
)
BLACK, CHESTNUT, AUBURN, GREY = "#241c22", "#5a3826", "#8d4a2b", "#b9b5b8"
Skin = tuple[str, str]
Point = tuple[float, float]


def shape(d: str, fill: str, extra: str = "") -> str:
    return f'<path d="{d}" fill="{fill}"{extra}/>'


def line(d: str, colour: str, width: float) -> str:
    return (
        f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    )


def oval(x: float, y: float, rx: float, ry: float, fill: str) -> str:
    return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{fill}"/>'


def box(x: float, y: float, w: float, h: float, fill: str, r: float = 0) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"/>'


def move(content: str, x: float, y: float, scale: float = 1, turn: float = 0) -> str:
    return f'<g transform="translate({x} {y}) rotate({turn}) scale({scale})">{content}</g>'


# Hair, around a head whose centre is 0, 0. Behind the head, then in front of it.
HAIR = {
    "short": (
        "",
        "M-21 -4C-25 -30 -10 -37 3 -36C20 -36 25 -22 21 -3C19 -8 18 -13 15 -17"
        "C6 -13 -8 -14 -15 -19C-18 -14 -19 -9 -21 -4Z",
    ),
    "quiff": (
        "",
        "M-21 -3C-24 -19 -20 -28 -13 -31C-4 -42 21 -40 23 -26C24 -17 22 -9 21 -3"
        "C19 -9 19 -14 16 -18C6 -20 -6 -17 -16 -19C-18 -14 -20 -9 -21 -3Z",
    ),
    "long": (
        "M-22 -8C-26 -38 26 -38 22 -8C22 8 25 22 28 38C15 45 -15 45 -28 38C-25 22 -22 8 -22 -8Z",
        "M-20 2C-24 -28 -8 -35 2 -34C18 -34 23 -20 20 2C17 -8 12 -16 5 -22C-2 -13 -13 -9 -20 2Z",
    ),
    "bob": (
        "M-23 -8C-26 -38 26 -38 23 -8C24 2 25 10 24 19C14 24 -14 24 -24 19C-25 10 -24 2 -23 -8Z",
        "M-20 0C-23 -28 -9 -34 2 -34C17 -34 23 -21 20 0C18 -8 16 -12 14 -16C4 -12 -9 -13 -15 -17"
        "C-17 -12 -19 -7 -20 0Z",
    ),
    "bun": (
        "M-11 -40a12 11 0 1 1 24 0a12 11 0 1 1 -24 0Z",
        "M-20 -2C-24 -28 -9 -35 1 -35C17 -35 24 -22 20 -2C18 -11 14 -17 8 -21C0 -16 -12 -15 -20 -2Z",
    ),
    "afro": (
        "M-30 -14C-34 -32 -20 -48 0 -48C20 -48 34 -32 30 -14C31 0 24 8 17 8L-17 8C-24 8 -31 0 -30 -14Z",
        "M-20 -3C-24 -20 -16 -28 0 -28C16 -28 24 -20 20 -3C18 -10 16 -15 12 -18C4 -20 -4 -20 -12 -18"
        "C-16 -15 -18 -10 -20 -3Z",
    ),
    "fade": (
        "",
        "M-20 -8C-22 -28 -12 -34 0 -34C12 -34 22 -28 20 -8C18 -13 17 -17 14 -20C5 -22 -5 -22 -14 -20"
        "C-17 -17 -18 -13 -20 -8Z",
    ),
}


def head(
    x: float,
    y: float,
    skin: Skin,
    hair: str,
    colour: str,
    *,
    look: float = 0,
    scale: float = 1,
    beard: str = "",
    glasses: bool = False,
    scarf: str = "",
    is_open: bool = False,
) -> str:
    """A head with a neck. `look` moves the features: -5 looks left, 5 looks right."""
    tone, shade = skin
    behind, front = HAIR[hair]
    parts = [shape(behind, colour)] if behind and not scarf else []
    if scarf:
        parts.append(
            shape(
                "M-26 -6C-29 -42 29 -42 26 -6C27 12 30 26 40 40C30 60 -30 60 -40 40C-30 26 -27 12 -26 -6Z",
                scarf,
            )
        )
    else:
        parts += [
            shape("M-9 12L-9 42C-4 49 4 49 9 42L9 12Z", tone),
            shape("M-9 20C-4 28 5 28 9 20L9 28C3 33 -5 31 -9 26Z", shade),
        ]
        parts += [oval(-20 + look * 0.4, 1, 4, 6, tone), oval(20 + look * 0.4, 1, 4, 6, tone)]
    parts.append(
        shape(
            "M-19 -10C-19 -33 19 -33 19 -10L18.500 5C17 18 8 27 0 27C-8 27 -17 18 -18.500 5Z", tone
        )
    )
    if beard:
        parts.append(
            shape(
                "M-18.800 2C-17 18 -8 28 0 28C8 28 17 18 18.800 2C15 9 11 10 6 9.500C2 8 -2 8 -6 9.500C-11 10 -15 9 -18.800 2Z",
                beard,
            )
        )
    f = look
    brow = beard or colour if hair != "grey" else GREY
    parts += [
        oval(-7.500 + f, -2, 1.900, 2.400, INK),
        oval(7.500 + f, -2, 1.900, 2.400, INK),
        line(f"M{-11.500 + f} -8.500Q{-7.500 + f} -11 {-4 + f} -9", brow, 1.800),
        line(f"M{4 + f} -9Q{7.500 + f} -11 {11.500 + f} -8.500", brow, 1.800),
        line(
            f"M{0.500 + f * 1.300} -1Q{2.500 + f * 1.500} 5 {-0.500 + f * 1.300} 5.500",
            shade,
            1.700,
        ),
    ]
    if is_open:
        parts.append(
            shape(
                f"M{-6 + f} 11Q{f} 13 {6 + f} 11Q{4.500 + f} 19 {f} 19Q{-4.500 + f} 19 {-6 + f} 11Z",
                "#fff",
            )
        )
    else:
        parts.append(
            line(
                f"M{-5.500 + f} 12.500Q{f} 17 {5.500 + f} 12.500",
                "#9b3f36" if not beard else PAPER,
                2,
            )
        )
    if glasses:
        for side in (-7.500, 7.500):
            parts.append(
                f'<circle cx="{side + f}" cy="-2" r="6.200" fill="none" stroke="{INK}" stroke-width="1.700"/>'
            )
        parts.append(line(f"M{-1.300 + f} -2.500L{1.300 + f} -2.500", INK, 1.700))
    if scarf:
        parts.append(
            shape(
                "M-20 -8C-20 -36 20 -36 20 -8L20 6C17 22 9 30 0 30C-9 30 -17 22 -20 6ZM-16.500 -9L-16.500 5C-15 17 -7 25.500 0 25.500C7 25.500 15 17 16.500 5L16.500 -9C16 -27 -16 -27 -16.500 -9Z",
                scarf,
                ' fill-rule="evenodd"',
            )
        )
        parts.append(line("M-20 24Q0 44 27 29", "#00000022", 3))
    else:
        parts.append(shape(front, colour))
    return move("".join(parts), x, y, scale)


def torso(
    x: float,
    y: float,
    colour: str,
    *,
    wide: float = 46,
    tall: float = 130,
    neck: str = "round",
    under: str = PAPER,
) -> str:
    """Shoulders and chest. `y` is the base of the neck."""
    w = wide
    body = shape(
        f"M-11 -3C-20 3 {-w + 8} 4 {-w} 20C{-w - 3} 45 {-w + 4} {tall * 0.6} {-w + 6} {tall}L{w - 6} {tall}C{w - 4} {tall * 0.6} {w + 3} 45 {w} 20C{w - 8} 4 20 3 11 -3C6 8 -6 8 -11 -3Z",
        colour,
    )
    if neck == "shirt":
        body += shape("M-11 -3L0 13L-9 20L-17 1ZM11 -3L0 13L9 20L17 1Z", under) + line(
            f"M0 14L0 {tall}", "#00000022", 1.500
        )
    elif neck == "open":
        body += shape(f"M-11 -3C-6 8 6 8 11 -3L16 2L10 {tall}L-10 {tall}L-16 2Z", under)
        body += shape("M-16 2L-21 3L-15 34L-9 26ZM16 2L21 3L15 34L9 26Z", "#00000022")
    elif neck == "hood":
        body += line("M-15 -1C-12 14 12 14 15 -1", "#00000022", 5) + line(
            "M-5 11L-6 27M5 11L6 27", PAPER, 2
        )
    return move(body, x, y)


def arm(
    shoulder: Point,
    elbow: Point,
    hand: Point,
    sleeve: str,
    skin: Skin,
    *,
    short: bool = False,
    wide: float = 19,
) -> str:
    """An arm bent at the elbow. The hand is a simple mitten that can hold something."""
    (a, b), (c, d), (e, f) = shoulder, elbow, hand
    lower = line(f"M{c} {d}L{e} {f}", skin[0], wide * 0.62)
    path, width = f"M{a} {b}L{c} {d}", wide
    if not short:
        # The sleeve ends a little before the wrist.
        g, h = c + (e - c) * 0.72, d + (f - d) * 0.72
        path, width = f"M{a} {b}L{c} {d}L{g} {h}", wide * 0.92
    # A thin shadow keeps the sleeve apart from clothes of the same colour.
    shadow = line(path, "#0000002b", width + 3)
    return lower + shadow + line(path, sleeve, width) + oval(e, f, 7.500, 7.500, skin[0])


def bubble(
    x: float, y: float, w: float, h: float, fill: str, content: str, *, left: bool = True
) -> str:
    tail = (
        f"M{x + 14} {y + h - 2}L{x + 8} {y + h + 13}L{x + 30} {y + h - 2}Z"
        if left
        else f"M{x + w - 14} {y + h - 2}L{x + w - 8} {y + h + 13}L{x + w - 30} {y + h - 2}Z"
    )
    return shape(tail, fill) + box(x, y, w, h, fill, 11) + content


def words(x: float, y: float, colour: str, *widths: float) -> str:
    """Lines that stand for a text: no letter to translate or to misread."""
    return "".join(
        line(f"M{x} {y + n * 11}h{width}", colour, 4.500) for n, width in enumerate(widths)
    )


def plant(x: float, y: float, pot: str = CORAL, scale: float = 1) -> str:
    leaves = "".join(
        shape(d, c)
        for d, c in (
            ("M0 0C-22 -14 -26 -34 -22 -48C-8 -40 0 -22 0 0Z", LEAF),
            ("M0 0C22 -12 28 -30 25 -44C10 -38 1 -22 0 0Z", LEAF),
            ("M0 2C-9 -20 -7 -44 2 -62C11 -44 9 -20 0 2Z", "#54997f"),
        )
    )
    return move(leaves + shape("M-15 0L15 0L11 26L-11 26Z", pot), x, y, scale)


def scene(ground: str, blob: str, content: str) -> str:
    """The same frame for every picture: a flat ground and one large soft shape."""
    back = box(0, 0, 320, 240, ground) + shape(
        "M30 128C18 62 74 22 150 22C220 22 284 40 296 100C312 170 262 236 176 240L92 240C52 226 36 180 30 128Z",
        blob,
    )
    return back + content


def level_a1() -> str:
    """Somebody says hello."""
    person = (
        torso(146, 140, CORAL, wide=48, neck="hood")
        + line("M108 150L112 240M184 150L180 240", YELLOW, 9)
        + arm((103, 164), (90, 208), (104, 240), CORAL, BROWN)
        + arm((190, 162), (226, 178), (232, 122), CORAL, BROWN)
        # An open hand
        + line("M232 120L226 104M233 119L233 101M235 120L241 104M229 124L220 115", BROWN[0], 5)
        + head(146, 98, BROWN, "afro", BLACK, look=3, scale=1.150, is_open=True)
    )
    talk = bubble(206, 34, 78, 40, YELLOW, words(220, 49, DEEP, 50, 30))
    return scene(MIST, PAPER, talk + person)


def food() -> str:
    """Cooking at home."""
    shelf = (
        box(36, 70, 74, 6, WOOD, 3)
        + box(44, 46, 14, 24, YELLOW, 4)
        + box(62, 52, 16, 18, CORAL, 4)
        + box(82, 42, 12, 28, PETROL, 4)
    )
    cook = (
        torso(178, 128, PETROL, wide=46, neck="round")
        + shape("M152 152L204 152L212 240L144 240Z", PAPER)
        + line("M160 130L157 154M196 130L199 154", PAPER, 5)
        + head(178, 86, OLIVE, "short", BLACK, look=-4, scale=1.120, beard=BLACK)
    )
    counter = box(0, 206, 320, 34, WOOD) + box(0, 206, 320, 5, "#d59a68")
    bowl = shape("M66 172L142 172C140 196 126 207 104 207C82 207 68 196 66 172Z", CORAL)
    salad = (
        "".join(
            oval(x, y, rx, 9, c)
            for x, y, rx, c in (
                (80, 169, 13, LEAF),
                (100, 164, 15, "#54997f"),
                (124, 169, 14, LEAF),
            )
        )
        + oval(92, 165, 7, 7, "#d9503f")
        + oval(114, 162, 7, 7, "#d9503f")
        + oval(104, 168, 5, 5, YELLOW)
    )
    arms = (
        arm((137, 150), (120, 186), (134, 156), PETROL, OLIVE, short=True)
        + line("M136 158L108 146", WOOD, 5)
        + oval(104, 145, 8, 5.500, WOOD)
        + arm((220, 150), (244, 190), (222, 201), PETROL, OLIVE, short=True)
    )
    board = (
        box(196, 200, 84, 7, "#e3b98d", 3)
        + shape("M236 199C236 186 262 186 262 199Z", YELLOW)
        + oval(274, 195, 6, 5, "#d9503f")
    )
    return scene(SAND, PAPER, shelf + cook + bowl + salad + counter + board + arms)


def travel() -> str:
    """Waiting for the train with a suitcase."""
    train = (
        shape(
            "M150 74L320 74L320 196L132 196C124 196 120 188 123 178L134 92C136 80 140 74 150 74Z",
            PETROL,
        )
        + shape("M156 90L190 90L190 132L146 132L150 96C151 92 153 90 156 90Z", MIST)
        + box(204, 90, 48, 42, MIST, 5)
        + box(264, 90, 60, 42, MIST, 5)
        + box(128, 150, 192, 9, YELLOW)
        + oval(140, 176, 6, 5, PAPER)
        + box(120, 196, 200, 8, DEEP)
    )
    platform = box(0, 204, 320, 36, "#d9d2c4") + box(0, 204, 320, 5, YELLOW)
    person = (
        shape("M58 126C46 130 42 176 48 190L70 190L70 126Z", DEEP)
        + torso(88, 122, YELLOW, wide=38, neck="open", under=PAPER)
        + shape("M56 200C54 224 56 240 56 240L122 240C122 224 122 212 118 200Z", INK)
        + line("M70 124L74 178", DEEP, 7)
        + head(88, 82, GOLDEN, "long", CHESTNUT, look=5, scale=1.050)
        + arm((55, 142), (50, 176), (72, 190), YELLOW, GOLDEN)
        + arm((121, 142), (134, 170), (146, 178), YELLOW, GOLDEN)
    )
    case = (
        line("M146 180L146 156M166 180L166 156M146 156L166 156", INK, 4)
        + box(134, 178, 44, 54, CORAL, 7)
        + line("M146 188L146 222M156 188L156 222M166 188L166 222", "#c96f59", 3)
        + oval(143, 234, 4, 4, INK)
        + oval(169, 234, 4, 4, INK)
    )
    return scene(MIST, PAPER, train + platform + person + case)


def work() -> str:
    """A technician and her tools."""
    wall = box(34, 58, 88, 70, PETROL, 6)
    tools = (
        line("M54 74L54 112", WOOD, 6)
        + box(43, 70, 22, 10, LINE, 3)
        + line("M80 86L80 114", YELLOW, 7)
        + line("M80 86L80 72", LINE, 4)
        + line("M104 84L104 112", PAPER, 6)
        + f'<circle cx="104" cy="77" r="7" fill="none" stroke="{LINE}" stroke-width="5" stroke-dasharray="34 10" stroke-dashoffset="-14"/>'
    )
    person = (
        torso(190, 136, CORAL, wide=46, neck="shirt", under="#f7b9a8")
        + shape("M160 176L220 176L228 240L152 240Z", PETROL)
        + line("M168 142L166 178M212 142L214 178", PETROL, 9)
        + box(176, 190, 28, 20, DEEP, 4)
        + line("M184 188L184 180M194 188L194 178", YELLOW, 4)
        + head(190, 96, PORCELAIN, "bob", AUBURN, look=-3, scale=1.100)
        + shape("M160 84C160 46 220 46 220 84Z", YELLOW)
        + box(154, 82, 72, 7, "#e2ab1d", 3)
        + box(184, 54, 12, 28, "#e2ab1d", 5)
    )
    tablet = arm((149, 158), (132, 200), (156, 208), CORAL, PORCELAIN) + arm(
        (232, 158), (250, 198), (228, 208), CORAL, PORCELAIN
    )
    plan = move(
        box(-38, -22, 76, 44, INK, 5)
        + box(-33, -17, 66, 34, MIST, 2)
        + line("M-24 8L-8 -6L6 4L24 -10", PETROL, 4),
        192,
        212,
    )
    return scene(SAND, PAPER, wall + tools + person + plan + tablet)


def level_a2() -> str:
    """Two friends talk in a café."""
    left = torso(98, 142, YELLOW, wide=42, neck="round") + head(
        98, 102, DARK, "fade", BLACK, look=5, scale=1.050, is_open=True
    )
    right = torso(222, 142, PETROL, wide=42, neck="round") + head(
        222, 102, PORCELAIN, "bun", AUBURN, look=-5, scale=1.050, glasses=True
    )
    table = box(30, 206, 260, 9, WOOD, 4) + box(150, 215, 20, 30, "#9a6239")
    cups = "".join(
        shape(f"M{x} 188L{x + 24} 188L{x + 21} 206L{x + 3} 206Z", colour)
        + line(f"M{x + 24} 192q8 1 0 8", colour, 3)
        for x, colour in ((112, CORAL), (184, YELLOW))
    )
    arms = (
        arm((62, 164), (56, 196), (88, 201), YELLOW, DARK)
        + arm((134, 164), (150, 186), (142, 156), YELLOW, DARK)
        + arm((258, 164), (266, 196), (236, 201), PETROL, PORCELAIN)
        + arm((186, 164), (170, 192), (192, 198), PETROL, PORCELAIN)
    )
    talk = bubble(112, 40, 54, 34, CORAL, words(123, 52, PAPER, 32, 20)) + bubble(
        158, 68, 44, 30, PETROL, words(168, 79, PAPER, 24, 14), left=False
    )
    return scene(SAND, PAPER, talk + left + right + table + arms + cups)


def level_b1() -> str:
    """Somebody presents an idea to a group, at ease."""
    board = (
        box(150, 48, 134, 92, PETROL, 8)
        + line("M168 122L192 100L214 110L246 74", YELLOW, 6)
        + oval(246, 74, 6, 6, YELLOW)
        + words(168, 68, LINE, 44, 28)
    )
    speaker = (
        torso(104, 128, CORAL, wide=43, neck="open", under=PAPER)
        + head(104, 86, GOLDEN, "quiff", BLACK, look=4, scale=1.100, is_open=True)
        + arm((67, 150), (56, 188), (84, 196), CORAL, GOLDEN)
        + arm((141, 150), (168, 160), (184, 126), CORAL, GOLDEN)
    )
    public = move(
        shape(HAIR["bun"][0], AUBURN)
        + oval(0, -8, 24, 27, AUBURN)
        + box(-8, 12, 16, 22, PORCELAIN[0], 5)
        + shape("M-50 62C-48 28 -22 26 0 26C22 26 48 28 50 62Z", YELLOW),
        172,
        196,
    )
    public += move(
        oval(0, -12, 32, 32, BLACK)
        + box(-8, 12, 16, 22, DARK[0], 5)
        + shape("M-50 62C-48 28 -22 26 0 26C22 26 48 28 50 62Z", LEAF),
        256,
        198,
    )
    return scene(MIST, PAPER, board + speaker + public)


def every_topic() -> str:
    """Three people who learn together."""
    back = (
        torso(82, 150, LEAF, wide=40, neck="shirt", under="#7fb39f")
        + head(82, 110, PORCELAIN, "short", CHESTNUT, look=3)
        + torso(240, 150, CORAL, wide=40, neck="round")
        + head(240, 110, OLIVE, "short", BLACK, look=-3, scarf=PETROL)
    )
    front = (
        torso(160, 144, YELLOW, wide=46, neck="hood")
        + head(160, 100, DARK, "bun", BLACK, look=0, scale=1.120, is_open=True)
        + arm((119, 168), (112, 214), (138, 212), YELLOW, DARK)
        + arm((201, 168), (208, 214), (182, 212), YELLOW, DARK)
    )
    book = shape(
        "M160 196C148 186 130 186 118 190L118 228C130 224 148 224 160 234C172 224 190 224 202 228L202 190C190 186 172 186 160 196Z",
        PETROL,
    ) + line("M160 198L160 230", LINE, 3)
    hands = oval(119, 212, 7, 9, DARK[0]) + oval(201, 212, 7, 9, DARK[0])
    marks = (
        move(words(0, 0, YELLOW, 22, 14), 60, 52)
        + oval(230, 52, 7, 7, CORAL)
        + line("M248 48L264 48M256 40L256 56", PETROL, 5)
        + oval(100, 48, 5, 5, PETROL)
    )
    return scene(MIST, PAPER, marks + back + front + book + hands)


def family() -> str:
    """A grandmother between two grown-up grandchildren."""
    frame = (
        box(140, 34, 40, 30, WOOD, 3)
        + box(145, 39, 30, 20, MIST)
        + shape("M145 59L156 46L164 54L169 50L175 59Z", LEAF)
    )
    left = torso(88, 142, PETROL, wide=43, neck="round") + head(
        88, 100, BROWN, "quiff", BLACK, look=4, scale=1.080, beard=BLACK
    )
    right = torso(236, 146, YELLOW, wide=40, neck="round") + head(
        236, 106, GOLDEN, "long", BLACK, look=-4, scale=1.040, is_open=True
    )
    middle = (
        torso(162, 158, CORAL, wide=40, neck="open", under=PAPER)
        + head(162, 120, GOLDEN, "bun", GREY, look=0, glasses=True)
        + line("M147 134Q151 137 150 141M177 134Q173 137 174 141", GOLDEN[1], 1.500)
    )
    around = arm((52, 166), (54, 214), (84, 230), PETROL, BROWN) + arm(
        (124, 160), (140, 178), (133, 184), PETROL, BROWN
    )
    around += arm((270, 168), (272, 212), (240, 226), YELLOW, GOLDEN) + arm(
        (203, 164), (196, 186), (196, 184), YELLOW, GOLDEN
    )
    return scene(SAND, PAPER, frame + left + right + middle + around)


def home() -> str:
    """Watering a plant in the living room."""
    window = (
        box(48, 46, 84, 86, PETROL, 5)
        + box(54, 52, 33, 74, MIST)
        + box(93, 52, 33, 74, MIST)
        + shape("M54 126L54 104L70 92L87 108L87 126ZM93 126L93 98L108 86L126 104L126 126Z", LINE)
    )
    sofa = (
        box(34, 168, 150, 50, CORAL, 14)
        + box(26, 184, 26, 48, "#d97862", 11)
        + box(40, 200, 150, 32, "#e58470", 8)
        + box(66, 172, 36, 32, YELLOW, 7)
    )
    lamp = line("M278 116L278 236", INK, 4) + shape("M264 84L292 84L302 118L254 118Z", YELLOW)
    person = (
        shape("M170 236L174 196L232 196L236 240L170 240Z", INK)
        + torso(203, 130, LEAF, wide=40, tall=76, neck="round")
        + head(203, 90, PORCELAIN, "quiff", CHESTNUT, look=-4, scale=1.060)
        + arm((169, 152), (158, 178), (140, 168), LEAF, PORCELAIN, short=True)
        + arm((237, 152), (250, 184), (228, 200), LEAF, PORCELAIN, short=True)
    )
    can = (
        shape("M116 160L142 160L140 186L118 186Z", PETROL)
        + line("M118 178L98 162", PETROL, 5)
        + line("M142 164Q154 170 141 180", PETROL, 4)
        + line("M94 166L92 174M99 169L97 177", LINE, 2.500)
    )
    floor = box(0, 228, 320, 12, "#d8b48b")
    return scene(
        MIST, PAPER, window + lamp + sofa + floor + plant(82, 196, PAPER, 0.700) + person + can
    )


def health() -> str:
    """A nurse takes the blood pressure of a patient."""
    cross = box(142, 36, 40, 40, CORAL, 9) + line("M162 46L162 66M152 56L172 56", PAPER, 7)
    nurse = (
        torso(98, 136, PETROL, wide=43, neck="shirt", under=LINE)
        + line("M84 138C82 168 108 170 106 146", INK, 3)
        + oval(94, 163, 5, 5, LINE)
        + box(112, 172, 16, 14, PAPER, 3)
        + head(98, 94, OLIVE, "short", BLACK, look=4, scale=1.080, scarf=LINE)
    )
    patient = torso(232, 144, YELLOW, wide=43, neck="round") + head(
        232, 102, DARK, "fade", BLACK, look=-4, scale=1.080, beard=BLACK
    )
    table = box(20, 218, 290, 30, WOOD) + box(20, 218, 290, 5, "#d59a68")
    limb = (
        line("M196 166L186 198", YELLOW, 18)
        + line("M186 200L142 212", DARK[0], 13)
        + box(178, 178, 22, 20, INK, 6)
        + oval(138, 212, 8, 8, DARK[0])
    )
    hand = (
        arm((62, 160), (66, 204), (124, 206), PETROL, OLIVE, short=True)
        + line("M190 196C196 214 210 206 218 210", INK, 2.500)
        + box(216, 196, 40, 24, PAPER, 4)
        + words(223, 204, PETROL, 24, 14)
    )
    return scene(SAND, PAPER, cross + nurse + patient + table + limb + hand)


def nature() -> str:
    """Planting a young tree."""
    sun = shape(
        "M20 240L20 176C70 150 118 166 160 182C214 160 262 160 320 182L320 240Z", "#a9cbb6"
    ) + shape("M0 240L0 204C80 188 220 192 320 208L320 240Z", LEAF)
    mill = "".join(
        line(f"M{x} {y}L{x} {y + h}", LINE, 4)
        + "".join(
            move(shape("M0 0C4 -8 3 -18 0 -26C-3 -18 -3 -8 0 0Z", LINE), x, y, h / 70, turn)
            for turn in (10, 130, 250)
        )
        for x, y, h in ((262, 84, 92), (294, 112, 66))
    )
    tree = (
        line("M92 204L92 128", WOOD, 7)
        + line("M92 160L108 146M92 170L78 156", WOOD, 4)
        + oval(92, 104, 34, 30, "#54997f")
        + oval(70, 124, 20, 17, LEAF)
        + oval(114, 126, 21, 18, LEAF)
        + shape("M66 208C74 194 110 194 118 208Z", "#8a5a38")
    )
    person = (
        torso(188, 132, CORAL, wide=42, neck="round")
        + shape("M158 186L218 186L226 240L150 240Z", PETROL)
        + line("M170 136L168 190M206 136L208 190", PETROL, 8)
        + head(188, 90, GOLDEN, "bob", BLACK, look=-4, scale=1.080, is_open=True)
        + arm((152, 154), (136, 184), (118, 172), CORAL, GOLDEN)
    )
    spade = (
        line("M242 128L242 206", WOOD, 6)
        + line("M232 128L252 128", WOOD, 6)
        + shape("M231 204L253 204L251 226L242 236L233 226Z", LINE)
    )
    return scene(
        MIST,
        PAPER,
        mill + sun + tree + person + spade + arm((224, 154), (246, 176), (242, 152), CORAL, GOLDEN),
    )


def time() -> str:
    """Looking at a watch beside a large clock."""
    marks = "".join(
        move(line("M0 -40L0 -35", INK, 4), 94, 106, 1, turn) for turn in range(0, 360, 30)
    )
    clock = (
        oval(94, 106, 58, 58, PETROL)
        + oval(94, 106, 49, 49, "#ffffff")
        + marks
        + line("M94 106L94 78", INK, 6)
        + line("M94 106L118 120", CORAL, 6)
        + oval(94, 106, 5, 5, INK)
    )
    calendar = (
        box(44, 176, 66, 56, MIST, 6)
        + box(44, 176, 66, 15, CORAL, 5)
        + "".join(
            box(52 + 14 * (n % 4), 198 + 13 * (n // 4), 8, 7, CORAL if n == 6 else PETROL, 2)
            for n in range(8)
        )
    )
    person = (
        torso(208, 134, YELLOW, wide=45, neck="open", under=PAPER)
        + head(208, 92, BROWN, "long", BLACK, look=-4, scale=1.120, glasses=True)
        + arm((169, 158), (152, 206), (194, 196), YELLOW, BROWN)
        + arm((247, 158), (262, 206), (222, 204), YELLOW, BROWN)
    )
    watch = move(
        box(-5, -9, 10, 18, INK, 2)
        + oval(0, 0, 8, 8, INK)
        + oval(0, 0, 5.500, 5.500, "#ffffff")
        + line("M0 0L0 -3M0 0L2.500 0", INK, 1.300),
        180,
        199,
        1.150,
        -14,
    )
    return scene(SAND, PAPER, clock + calendar + person + watch)


def level_b2() -> str:
    """A discussion in a radio studio."""
    panel = "".join(
        box(34 + 44 * n, 38, 38, 38, colour, 5) for n, colour in enumerate((LINE, MIST, LINE, MIST))
    )
    sign = box(222, 40, 64, 28, CORAL, 8) + words(236, 54, PAPER, 36)

    def microphone(x: float, turn: float) -> str:
        head_of_it = box(-9, -17, 18, 30, INK, 9) + line("M-8 -4L8 -4M-8 2L8 2", LINE, 2)
        return line(f"M{x} 212L{x} 180", INK, 4) + move(head_of_it, x, 168, 1, turn)

    left = (
        torso(92, 142, LEAF, wide=43, neck="shirt", under="#7fb39f")
        + head(92, 100, PORCELAIN, "quiff", AUBURN, look=5, scale=1.080, beard=AUBURN, is_open=True)
        + arm((56, 166), (48, 206), (78, 212), LEAF, PORCELAIN)
        + arm((128, 166), (148, 190), (152, 152), LEAF, PORCELAIN)
    )
    right = (
        torso(230, 142, YELLOW, wide=43, neck="open", under=PAPER)
        + head(230, 100, DARK, "afro", BLACK, look=-5, scale=1.050, glasses=True)
        + arm((266, 166), (276, 206), (246, 212), YELLOW, DARK)
        + arm((194, 166), (180, 200), (200, 210), YELLOW, DARK)
    )
    desk = box(14, 212, 300, 30, PETROL) + box(14, 212, 300, 6, DEEP)
    return scene(
        MIST, PAPER, panel + sign + left + right + microphone(124, 24) + microphone(192, -24) + desk
    )


def level_c1() -> str:
    """Writing among books."""
    shelf = box(24, 60, 272, 6, WOOD) + box(24, 116, 272, 6, WOOD)
    books = ""
    for row, bottom in enumerate((60, 116)):
        x = 40.0
        for n in range(17):
            wide, tall = 9 + (n * 5 + row * 3) % 7, 26 + (n * 7 + row * 5) % 15
            colour = (PETROL, CORAL, YELLOW, LEAF, LINE, DEEP)[(n * 5 + row) % 6]
            books += box(x, bottom - tall, wide, tall, colour, 1.5)
            x += wide + 2
    person = (
        torso(160, 146, CORAL, wide=46, neck="shirt", under="#f7b9a8")
        + head(160, 104, OLIVE, "bun", BLACK, look=3, scale=1.120, glasses=True)
        + arm((119, 170), (104, 210), (136, 216), CORAL, OLIVE)
        + arm((201, 170), (222, 206), (190, 208), CORAL, OLIVE)
    )
    desk = box(10, 220, 310, 30, WOOD) + box(10, 220, 310, 5, "#d59a68")
    sheet = shape("M122 212L188 212L194 222L116 222Z", "#ffffff") + line(
        "M188 206L202 184", INK, 4.500
    )
    lamp = (
        line("M258 220L258 172L238 150", INK, 4)
        + shape("M222 158L236 138L254 152L236 170Z", YELLOW)
        + box(244, 214, 28, 6, INK, 3)
    )
    pile = box(48, 210, 48, 10, PETROL, 2) + box(52, 200, 42, 10, YELLOW, 2)
    return scene(SAND, PAPER, shelf + books + person + desk + pile + sheet + lamp)


def media() -> str:
    """Reading the newspaper, with a radio on the table."""
    radio = (
        line("M66 170L46 118", INK, 3)
        + box(36, 168, 78, 46, CORAL, 7)
        + oval(58, 191, 14, 14, DEEP)
        + oval(58, 191, 6, 6, LINE)
        + box(80, 178, 26, 9, PAPER, 2)
        + oval(86, 200, 4, 4, YELLOW)
        + oval(99, 200, 4, 4, YELLOW)
    )
    waves = "".join(
        line(f"M{40 - 9 * n} 104Q{46 - 4 * n} {92 - 8 * n} 58 {90 - 9 * n}", LINE, 4)
        for n in range(2)
    )
    person = torso(202, 130, PETROL, wide=46, neck="round") + head(
        202, 88, BROWN, "bob", BLACK, look=-1, scale=1.120, glasses=True
    )
    paper = (
        shape("M136 146L202 154L202 224L136 214Z", "#ffffff")
        + shape("M268 146L202 154L202 224L268 214Z", "#ece7dc")
        + shape("M145 156L193 162L193 170L145 164Z", INK)
        + shape("M145 172L166 175L166 197L145 194Z", LINE)
        + line("M173 179L193 182M173 188L193 191M173 197L193 200M146 203L193 210", "#8b8698", 3)
        + line("M211 170L258 164M211 180L258 174M211 190L258 184M211 200L240 196", "#8b8698", 3)
    )
    hands = arm((160, 154), (128, 200), (138, 186), PETROL, BROWN) + arm(
        (244, 154), (278, 200), (267, 186), PETROL, BROWN
    )
    table = box(10, 214, 310, 30, WOOD) + box(10, 214, 310, 5, "#d59a68")
    return scene(MIST, PAPER, waves + radio + person + hands + paper + table)


def office() -> str:
    """At the counter of an office."""
    board = (
        box(40, 42, 112, 34, PETROL, 6)
        + words(52, 54, LINE, 52, 34)
        + box(120, 50, 22, 18, YELLOW, 3)
    )
    clerk = (
        torso(100, 146, LEAF, wide=42, neck="shirt", under="#7fb39f")
        + head(100, 106, GOLDEN, "short", GREY, look=5, scale=1.050, glasses=True)
        + arm((65, 168), (56, 200), (84, 208), LEAF, GOLDEN)
        + arm((135, 168), (150, 196), (160, 204), LEAF, GOLDEN)
    )
    visitor = (
        torso(236, 140, CORAL, wide=44, neck="hood")
        + head(236, 98, DARK, "long", BLACK, look=-5, scale=1.080, is_open=True)
        + arm((273, 164), (282, 202), (252, 206), CORAL, DARK)
        + arm((199, 164), (188, 194), (196, 204), CORAL, DARK)
    )
    desk = box(10, 210, 310, 34, WOOD) + box(10, 210, 310, 5, "#d59a68")
    form = shape("M150 196L206 196L212 212L144 212Z", "#ffffff") + line(
        "M158 201L186 201M156 206L176 206", PETROL, 2.500
    )
    stamp = box(48, 204, 22, 7, INK, 2) + box(54, 190, 10, 14, CORAL, 4)
    return scene(SAND, PAPER, board + clerk + visitor + desk + form + stamp)


def idioms() -> str:
    """« Poser un lapin »: somebody waits, and only a rabbit came."""
    rabbit = (
        move(shape("M0 0C-13 -14 -13 -44 -3 -54C8 -46 10 -16 6 0Z", PAPER), 222, 112, 1, -8)
        + move(shape("M0 0C-6 -14 -6 -34 -1 -42C5 -34 5 -14 3 0Z", CORAL), 222, 108, 1, -8)
        + move(shape("M0 0C-8 -14 -6 -46 5 -54C14 -44 14 -14 7 0Z", PAPER), 238, 112, 1, 12)
        + move(shape("M0 0C-4 -14 -2 -34 4 -42C9 -34 8 -14 4 0Z", CORAL), 239, 108, 1, 12)
        + shape("M190 230C184 176 204 156 232 156C260 156 280 176 274 230Z", PAPER)
        + oval(231, 130, 30, 27, PAPER)
        + oval(220, 126, 3, 4, INK)
        + oval(240, 126, 3, 4, INK)
        + shape("M226 135L234 135L230 140Z", CORAL)
        + line("M230 140Q226 146 221 143M230 140Q234 146 239 143", INK, 2)
        + line("M212 137L196 134M212 141L197 143M248 137L264 134M248 141L263 143", LINE, 2)
        + shape("M231 160L214 152L214 170ZM231 160L248 152L248 170Z", YELLOW)
        + oval(231, 161, 4, 5, "#e2ab1d")
    )
    chair = box(196, 176, 78, 10, WOOD, 4) + line("M196 180L190 240M274 180L280 240", WOOD, 7)
    person = (
        torso(92, 142, YELLOW, wide=43, neck="open", under=PAPER)
        + head(92, 100, OLIVE, "quiff", BLACK, look=5, scale=1.080)
        + arm((55, 166), (46, 204), (76, 206), YELLOW, OLIVE)
        + arm((129, 166), (146, 196), (122, 176), YELLOW, OLIVE)
    )
    table = box(40, 208, 146, 8, PETROL, 4) + box(108, 216, 10, 30, DEEP)
    cup = shape("M146 190L170 190L167 208L149 208Z", CORAL) + line("M170 194q8 1 0 8", CORAL, 3)
    wonder = bubble(
        118,
        38,
        40,
        40,
        PETROL,
        line("M132 52Q138 44 144 50Q146 57 138 60L138 63", PAPER, 4)
        + oval(138, 70, 2.500, 2.500, PAPER),
    )
    return scene(MIST, "#e9f1ef", chair + rabbit + person + table + cup + wonder)


PICTURES = {
    "a1": level_a1,
    "a2": level_a2,
    "b1": level_b1,
    "b2": level_b2,
    "c1": level_c1,
    "tous-les-themes": every_topic,
    "demarches-et-societe": office,
    "environnement": nature,
    "expressions-imagees": idioms,
    "famille": family,
    "logement": home,
    "medias": media,
    "nombres-et-heure": time,
    "nourriture": food,
    "sante": health,
    "travail": work,
    "voyages-et-transports": travel,
}


def main() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name, draw in PICTURES.items():
        text = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="18 21 292 219" width="320" height="240">'
            f"{draw()}</svg>\n"
        )
        (FOLDER / f"{name}.svg").write_text(text)


if __name__ == "__main__":
    main()
