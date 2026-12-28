# Licences

The code is under the [AGPL-3.0](LICENSE), copyright (C) 2026 Hossein Kazempour. **The files below are not under the AGPL.** They keep their own licence.

| Content | Files | Author | Licence |
|---|---|---|---|
| Drawings and reactions | `content/pictures/*.svg` marked `OpenMoji` in `pictures.csv`, `static/img/reactions` | [OpenMoji](https://openmoji.org/) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| Topic illustrations made of OpenMoji drawings | `content/pictures/theme-*.svg` that name OpenMoji in `pictures.csv` | OpenMoji; arranged on a coloured shape for this site | CC BY-SA 4.0 |
| Other topic illustrations | The other `content/pictures/theme-*.svg` | Drawn for this site with the help of an AI (Claude) | CC BY-SA 4.0 |
| Drawings of the level and topic cards | `static/img/cartes/*.svg`, 12 files made by `scripts/make_card_pictures.py`. No outside drawing, trace or library | Hossein Kazempour, drawn with the help of an AI (Claude) | CC BY-SA 4.0 |
| Photos | `content/pictures/*.webp` | Named in `pictures.csv`, with the original page | CC0 or public domain |
| Font Outfit | `static/fonts/outfit.woff2` | The Outfit Project Authors | [SIL Open Font License 1.1](static/fonts/outfit-OFL.txt) |
| Music and sounds | `static/sounds/*.mp3`, 19 files made by `scripts/compose_sounds.py`, without any outside recording | Hossein Kazempour, composed with the help of an AI (Claude) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| Mascot and icon | `templates/components/mascot.html`, `static/img/icon.svg`, `static/img/icons`, `static/img/share.png` | Hossein Kazempour | AGPL-3.0, like the code |
| 30 sample questions | `content/sample-questions.csv` | Hossein Kazempour, written with the help of an AI (Claude) | CC BY-SA 4.0 |
| Pictures of the help page | `static/img/aide` | Hossein Kazempour; they show OpenMoji drawings and the cards | CC BY-SA 4.0 |

`content/pictures/pictures.csv` is the reference: one line for each picture, with its author, licence and original page. The site shows the same information on the page **Sources et licences**.

All emojis designed by [OpenMoji](https://openmoji.org/) – the open-source emoji and icon project. License: CC BY-SA 4.0.

The complete question set of the original site is not in this repository and is not covered by these licences.

## Dependencies

They are installed separately and are not copied here. All are compatible with the AGPL-3.0. Checked on 2026-12-28 from the information inside each package.

| Used by the site | Licence |
|---|---|
| Django, Channels, channels-redis, asgiref, uvicorn, websockets, segno, sqlparse, idna, click, python-dotenv, pycparser | BSD |
| Pydantic, argon2-cffi, redis-py, anyio, h11, httptools, watchfiles, PyYAML, cffi and small helpers | MIT or MIT-0 |
| uvloop | MIT or Apache-2.0 |
| msgpack | Apache-2.0 |
| Pillow | MIT-CMU |
| typing-extensions | PSF-2.0 |
| psycopg, psycopg-binary, psycopg-pool | LGPL-3.0 |

Only for development: pytest, mypy, ruff, pre-commit, django-stubs and others (MIT), aiohttp, Playwright, coverage (Apache-2.0), pathspec and axe-core (MPL-2.0).

Separate programs, started next to the site: PostgreSQL (PostgreSQL License), Redis 8 (used under its AGPL-3.0 option), Caddy (Apache-2.0), Mailpit (MIT).
