"""Draw the icons for home screens and the picture shown with a link in messaging apps.

Uses the browser of the tests, so that the font and the colours are those of the site:
    docker compose run --rm e2e python scripts/make_site_pictures.py
"""

from base64 import b64encode
from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.sync_api import Browser, sync_playwright

IMAGES = Path("static/img")
FONT = b64encode(Path("static/fonts/outfit.woff2").read_bytes()).decode()
STYLE = f"""
@font-face {{ font-family: Outfit; src: url(data:font/woff2;base64,{FONT}); font-weight: 100 900; }}
* {{ box-sizing: border-box; margin: 0; }}
body {{ width: 1200px; height: 630px; display: flex; align-items: center; gap: 60px;
  padding: 0 70px; background: #07434c; color: #fff; font-family: Outfit; }}
.text {{ flex: 1; }}
.name {{ font-size: 88px; font-weight: 800; line-height: 1; word-spacing: 0.06em; }}
.bar {{ width: 120px; height: 12px; margin: 30px 0; border-radius: 6px; background: #ffc83a; }}
.what {{ font-size: 40px; font-weight: 500; line-height: 1.25; }}
.levels {{ margin-top: 24px; color: #cfe3e5; font-size: 32px; }}
.card {{ width: 500px; padding: 34px; border-radius: 12px; background: #f8f6f1; color: #1f1b2e; }}
.card p {{ margin-bottom: 26px; font-size: 42px; font-weight: 700; }}
.card span {{ display: inline-block; width: 96px; border-bottom: 5px solid #1f1b2e; }}
.card li {{ display: flex; align-items: center; margin-top: 14px; overflow: hidden;
  list-style: none;
  border: 2px solid #77718a; border-radius: 10px; background: #fff; font-size: 32px;
  font-weight: 600; }}
.card ol {{ padding: 0; }}
.card b {{ width: 66px; margin-right: 22px; color: #fff; font-size: 32px; line-height: 68px;
  text-align: center; }}
"""
COLOURS = ("#1f5fa8", "#7a3e9d", "#a84b00", "#1f1b2e")
ANSWERS = "".join(
    f'<li><b style="background:{colour}">{letter}</b>{word}</li>'
    for letter, colour, word in zip(
        "ABCD", COLOURS, ("sont", "êtes", "avons", "sommes"), strict=True
    )
)
SHARE = f"""<!doctype html><meta charset="utf-8"><style>{STYLE}</style>
<div class="text"><div class="name">Mots<br>en jeu</div><div class="bar"></div>
<div class="what">Le quiz de français<br>en direct</div>
<div class="levels">Niveaux A1, A2 et B1</div></div>
<div class="card"><p>Nous <span></span> en classe.</p><ol>{ANSWERS}</ol></div>"""


def shoot(browser: Browser, html: str, width: int, height: int) -> Image.Image:
    page = browser.new_page(viewport={"width": width, "height": height})
    page.set_content(html)
    page.evaluate("document.fonts.ready")
    picture = Image.open(BytesIO(page.screenshot())).convert("RGB")
    page.close()
    return picture


def icon(browser: Browser, size: int, *, margin: float = 0) -> Image.Image:
    """Phones cut the corners themselves, so the colour fills the whole square."""
    drawing = (IMAGES / "icon.svg").read_text().replace('rx="7"', "")
    inside = round(size * (1 - 2 * margin))
    html = f"""<!doctype html><style>body {{ margin: 0; display: grid; place-items: center;
        height: {size}px; background: #0b5c68; }} svg {{ width: {inside}px; }}</style>{drawing}"""
    return shoot(browser, html, size, size)


SHORTCUTS = {
    "rejoindre": '<path d="M9 5h10v14H9M3 12h11M10 8l4 4-4 4"/>',
    "entrainement": '<path d="M4 20l1-5L16 4l4 4L9 19zM13 7l4 4"/>',
}


def shortcut(browser: Browser, lines: str) -> Image.Image:
    html = f"""<!doctype html><style>body {{ margin: 0; display: grid; place-items: center;
        height: 96px; background: #0b5c68; }} svg {{ width: 56px; fill: none; stroke: #fff;
        stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }}</style>
        <svg viewBox="0 0 24 24">{lines}</svg>"""
    return shoot(browser, html, 96, 96)


def main() -> None:
    (IMAGES / "icons").mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        pictures = {
            "share.png": shoot(browser, SHARE, 1200, 630),
            "icons/apple-180.png": icon(browser, 180),
            "icons/icon-192.png": icon(browser, 192),
            "icons/icon-512.png": icon(browser, 512),
            # Android may keep only a circle of 80 % of the width.
            "icons/maskable-512.png": icon(browser, 512, margin=0.1),
            **{
                f"icons/{name}-96.png": shortcut(browser, lines)
                for name, lines in SHORTCUTS.items()
            },
        }
        browser.close()
    for name, picture in pictures.items():
        picture.quantize(128, dither=Image.Dither.NONE).save(IMAGES / name, optimize=True)


if __name__ == "__main__":
    main()
