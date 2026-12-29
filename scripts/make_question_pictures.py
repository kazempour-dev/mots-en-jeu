"""Draw scenes for the questions, in the style of the cards, into the picture library.

    docker compose run --rm tools python scripts/make_question_pictures.py
A new scene also needs its line in `content/pictures/pictures.csv`. A scene shows a situation,
never the answer of a question.
"""

from pathlib import Path

from make_card_pictures import (
    AUBURN,
    BLACK,
    BROWN,
    CHESTNUT,
    CORAL,
    DARK,
    DEEP,
    GOLDEN,
    GREY,
    INK,
    LEAF,
    LINE,
    MIST,
    OLIVE,
    PAPER,
    PETROL,
    PORCELAIN,
    SAND,
    WOOD,
    YELLOW,
    Skin,
    arm,
    box,
    bubble,
    head,
    line,
    move,
    oval,
    plant,
    scene,
    shape,
    torso,
    words,
)

FOLDER = Path("content/pictures")
TABLE = box(10, 212, 310, 34, WOOD) + box(10, 212, 310, 5, "#d59a68")


def person(
    x: float,
    skin: Skin,
    hair: str,
    colour: str,
    clothes: str,
    *,
    look: float = 0,
    neck: str = "round",
    is_open: bool = False,
    glasses: bool = False,
    beard: str = "",
    scarf: str = "",
    left: tuple[float, float] | None = None,
    right: tuple[float, float] | None = None,
) -> str:
    """Somebody seen from the waist up. `left` and `right` are the places of the hands."""
    hand_1, hand_2 = left or (x - 38, 236), right or (x + 38, 236)
    return (
        torso(x, 144, clothes, wide=43, neck=neck)
        + head(
            x,
            102,
            skin,
            hair,
            colour,
            look=look,
            scale=1.080,
            is_open=is_open,
            glasses=glasses,
            beard=beard,
            scarf=scarf,
        )
        + arm((x - 36, 168), (x - 46, 204), hand_1, clothes, skin)
        + arm((x + 36, 168), (x + 46, 204), hand_2, clothes, skin)
    )


def clock(x: float, y: float) -> str:
    face = oval(x, y, 21, 21, DEEP) + oval(x, y, 17, 17, "#ffffff")
    return face + line(f"M{x} {y - 10}L{x} {y}L{x + 8} {y + 4}", INK, 3)


def conversation() -> str:
    people = person(98, GOLDEN, "long", CHESTNUT, PETROL, look=5, is_open=True, right=(152, 182))
    people += person(228, DARK, "fade", BLACK, YELLOW, look=-5, neck="hood")
    talk = bubble(126, 34, 72, 38, "#ffffff", words(139, 48, PETROL, 46, 28))
    return scene(SAND, PAPER, talk + people)


def disagreement() -> str:
    people = person(92, OLIVE, "short", BLACK, CORAL, look=5, is_open=True, right=(150, 164))
    people += person(236, PORCELAIN, "bob", AUBURN, LEAF, look=-5, is_open=True, left=(178, 164))
    one = bubble(56, 28, 70, 32, PETROL, line("M74 44h34", PAPER, 5))
    two = bubble(206, 28, 70, 32, YELLOW, line("M224 44h34M241 34v20", DEEP, 5), left=False)
    return scene(MIST, PAPER, one + two + people)


def call() -> str:
    phone = move(box(-6, -13, 12, 26, INK, 3), 192, 106, 1, -8)
    waves = line("M210 88Q220 100 212 114M222 80Q238 100 224 122", CORAL, 4)
    caller = person(158, BROWN, "bun", BLACK, YELLOW, look=-2, is_open=True, right=(196, 116))
    window = box(40, 48, 62, 74, LINE, 4) + box(45, 53, 52, 64, "#e8f4f6", 2)
    window += line("M71 53v64M45 85h52", LINE, 4)
    return scene(MIST, PAPER, window + caller + phone + waves + plant(268, 214))


def meeting() -> str:
    board = box(142, 38, 142, 96, DEEP, 6) + box(148, 44, 130, 84, "#ffffff", 3)
    bars = "".join(
        box(162 + 28 * n, 118 - tall, 16, tall, colour, 2)
        for n, (tall, colour) in enumerate(((26, LINE), (44, CORAL), (34, PETROL), (58, YELLOW)))
    )
    speaker = person(
        88, PORCELAIN, "quiff", AUBURN, PETROL, look=4, neck="shirt", is_open=True, right=(150, 142)
    )
    public = "".join(
        shape(f"M{x - 34} 240C{x - 32} 206 {x + 32} 206 {x + 34} 240Z", clothes)
        + oval(x, 190, 19, 21, hair)
        for x, clothes, hair in ((190, LEAF, BLACK), (256, CORAL, CHESTNUT))
    )
    return scene(SAND, PAPER, board + bars + speaker + public)


def lesson() -> str:
    board = box(130, 34, 156, 88, WOOD, 5) + box(136, 40, 144, 76, DEEP, 2)
    board += words(150, 58, LINE, 88, 112, 64, 96)
    teacher = person(86, DARK, "bun", BLACK, CORAL, look=4, is_open=True, right=(140, 128))
    student = person(226, GOLDEN, "short", BLACK, YELLOW, look=-4, left=(196, 208))
    book = shape("M196 206L226 212L256 206L256 216L226 222L196 216Z", "#ffffff")
    return scene(MIST, PAPER, board + teacher + student + TABLE + book)


def bus_stop() -> str:
    post = box(256, 66, 6, 180, DEEP) + box(232, 44, 54, 38, YELLOW, 6)
    post += box(242, 54, 34, 16, DEEP, 3) + oval(250, 73, 3, 3, DEEP) + oval(268, 73, 3, 3, DEEP)
    post += box(240, 98, 38, 46, "#ffffff", 3) + words(246, 108, LINE, 26, 20, 26)
    who = person(100, PORCELAIN, "long", CHESTNUT, LEAF, look=5) + person(
        190, BROWN, "fade", BLACK, PETROL, look=4, neck="hood"
    )
    return scene(MIST, PAPER, post + who)


def moving() -> str:
    def carton(x: float, y: float, w: float, h: float) -> str:
        return (
            box(x, y, w, h, "#d59a68", 3)
            + box(x + w / 2 - 6, y, 12, h * 0.45, SAND)
            + line(f"M{x} {y}h{w}", WOOD, 4)
        )

    pile = carton(212, 164, 82, 76) + carton(224, 114, 60, 50) + plant(254, 112, CORAL, 0.8)
    who = person(116, OLIVE, "short", BLACK, PETROL, look=3, beard=BLACK, left=(82, 200))
    return scene(SAND, PAPER, pile + who + carton(74, 184, 90, 58) + oval(166, 206, 7, 7, OLIVE[0]))


def terrace() -> str:
    people = person(92, BROWN, "long", BLACK, CORAL, look=5, left=(74, 206), right=(140, 200))
    people += person(
        232, GOLDEN, "quiff", CHESTNUT, LEAF, look=-5, is_open=True, left=(188, 200), glasses=True
    )
    cups = "".join(
        shape(f"M{x} 192h26l-4 20h-18Z", colour) + line(f"M{x + 26} 196q9 1 0 9", colour, 3)
        for x, colour in ((128, YELLOW), (176, PETROL))
    )
    shade = shape("M40 58Q162 -8 284 58Z", YELLOW) + shape(
        "M118 58Q140 18 162 26Q184 18 206 58Z", PAPER
    )
    return scene(MIST, PAPER, shade + line("M162 26V212", DEEP, 5) + people + TABLE + cups)


def interview() -> str:
    people = person(
        92, GOLDEN, "bob", GREY, PETROL, look=5, neck="shirt", glasses=True, right=(134, 208)
    )
    people += person(232, DARK, "short", BLACK, SAND, look=-5, neck="shirt", left=(190, 208))
    sheet = shape("M108 204L152 204L158 216L100 216Z", "#ffffff") + line("M116 209h28", LINE, 3)
    frame = box(134, 44, 56, 42, LINE, 4) + shape("M140 80L156 60L166 70L174 62L184 80Z", PETROL)
    return scene(CORAL, "#fbe9e2", frame + people + TABLE + sheet)


def thinking() -> str:
    cloud = oval(222, 70, 34, 24, "#ffffff") + oval(250, 78, 30, 20, "#ffffff")
    cloud += oval(232, 88, 32, 16, "#ffffff") + oval(186, 104, 7, 6, "#ffffff")
    cloud += oval(174, 116, 4, 4, "#ffffff")
    cloud += line("M222 66Q230 54 240 64Q242 74 232 78L232 84", PETROL, 5) + oval(
        232, 94, 3, 3, PETROL
    )
    who = person(120, OLIVE, "afro", CHESTNUT, LEAF, look=4, right=(142, 142))
    return scene(MIST, "#e4eff0", cloud + who + plant(270, 226, CORAL, 0.9))


def neighbours() -> str:
    door = box(190, 40, 92, 206, DEEP, 4) + box(197, 47, 78, 200, "#e8dcc4", 2)
    who = person(236, PORCELAIN, "bun", GREY, CORAL, look=-5, glasses=True)
    guest = person(96, BROWN, "short", BLACK, YELLOW, look=5, is_open=True, right=(152, 186))
    cake = box(140, 188, 40, 5, "#ffffff", 2) + shape("M146 188Q160 162 174 188Z", WOOD)
    return scene(MIST, PAPER, door + who + guest + cake)


def letter() -> str:
    writer = person(150, PORCELAIN, "bob", BLACK, YELLOW, look=2, left=(122, 210), right=(178, 208))
    sheet = shape("M118 206L184 206L192 222L110 222Z", "#ffffff") + line(
        "M126 212h36M122 217h30", LINE, 2.500
    )
    pen = line("M178 206L194 180", INK, 4.500)
    cover = box(222, 196, 62, 40, "#ffffff", 3) + line("M224 198L253 218L282 198", CORAL, 3)
    return scene(SAND, PAPER, clock(256, 72) + writer + TABLE + sheet + pen + cover)


def reporter() -> str:
    people = person(
        92, DARK, "long", BLACK, PETROL, look=5, neck="open", is_open=True, right=(160, 158)
    )
    people += person(238, GOLDEN, "quiff", BLACK, CORAL, look=-5, is_open=True, beard=BLACK)
    tool = line("M160 162L172 140", INK, 6) + oval(175, 134, 9, 10, INK)
    houses = "".join(
        box(x, 90 - tall, 34, 60 + tall, colour, 2)
        for x, tall, colour in ((132, 30, LINE), (168, 46, MIST), (204, 20, LINE))
    )
    return scene(MIST, PAPER, houses + people + tool)


def late() -> str:
    who = person(
        134,
        BROWN,
        "quiff",
        BLACK,
        CORAL,
        look=5,
        is_open=True,
        neck="hood",
        left=(80, 186),
        right=(196, 168),
    )
    wind = line("M34 118h34M26 142h28M38 214h26", LINE, 5)
    bag = shape("M62 190h34l5 40h-44Z", PETROL) + line("M70 192Q79 172 88 192", PETROL, 4)
    return scene(SAND, PAPER, clock(244, 78) + wind + who + bag)


def gift() -> str:
    people = person(90, PORCELAIN, "short", AUBURN, LEAF, look=5, right=(142, 186))
    people += person(234, DARK, "bob", BLACK, YELLOW, look=-5, is_open=True, left=(184, 186))
    parcel = (
        box(140, 162, 46, 40, CORAL, 3) + box(158, 162, 9, 40, PAPER) + box(140, 177, 46, 8, PAPER)
    )
    parcel += line("M162 160Q144 142 148 158ZM163 160Q182 142 178 158Z", PETROL, 4)
    return scene(MIST, PAPER, people + parcel)


def screen() -> str:
    who = person(118, GOLDEN, "short", BLACK, PETROL, look=4, glasses=True, right=(178, 206))
    laptop = shape("M186 150L262 142L270 200L194 208Z", DEEP) + shape(
        "M192 155L257 148L264 195L199 202Z", "#e8f4f6"
    )
    laptop += line("M204 166L240 162M205 176L250 171M207 186L232 183", LINE, 4)
    laptop += box(160, 207, 114, 7, INK, 3)
    lamp = line("M58 212L58 158L80 136", INK, 4) + shape("M64 138L80 118L98 132L80 150Z", YELLOW)
    return scene(MIST, PAPER, lamp + who + TABLE + laptop)


PICTURES = {
    "appel": call,
    "arret-de-bus": bus_stop,
    "cadeau": gift,
    "conversation": conversation,
    "cours": lesson,
    "demenagement": moving,
    "desaccord": disagreement,
    "entretien": interview,
    "ordinateur": screen,
    "lettre": letter,
    "reflexion": thinking,
    "reportage": reporter,
    "retard": late,
    "reunion": meeting,
    "terrasse": terrace,
    "voisins": neighbours,
}


def main() -> None:
    for name, draw in PICTURES.items():
        text = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="18 21 292 219" width="320" height="240">'
            f"{draw()}</svg>\n"
        )
        (FOLDER / f"scene-{name}.svg").write_text(text)


if __name__ == "__main__":
    main()
