# Mots en jeu

[Français](README.fr.md)

A live French quiz for the classroom, for CEFR levels A1 to B1. The teacher shows the questions on the big screen, and the students answer on their phones with a PIN, without an account.

![The teacher's lobby, with the PIN and the players](static/img/aide/salon.webp)

- Live games, alone or in teams, for up to 200 players
- Four types of question: multiple choice, picture choice, written answer, words to put in order
- Shared question bank, picture library, guided CSV import
- Classes, reports, CSV export and free practice
- Little personal data: a first name or a pseudonym, replaced after 30 days, also in backups. No tracker, no outside request
- Pages in French, usable with a keyboard and checked with axe (WCAG 2.2 AA)

Responsible for the site, design and development: HOSSEIN KAZEMPOUR. Contact: [contact@motsenjeu.ch](mailto:contact@motsenjeu.ch).

## Try it

You need [Docker](https://docs.docker.com/get-docker/) with the Compose plugin.

```bash
git clone https://github.com/kazempour-dev/mots-en-jeu.git
cd mots-en-jeu
cp .env.example .env
docker compose up -d --build --wait
docker compose exec web python manage.py load_pictures
docker compose exec web python manage.py createsuperuser
```

Open http://localhost:8000 and sign in. The [installation guide](docs/installation.md) explains each step, the 30 sample questions and the test from a phone.

## Documentation

| Document | Content |
|---|---|
| [Installation](docs/installation.md) | On a computer, step by step |
| [Deployment](docs/deployment.md) | On a server, updates, backups |
| [Architecture](docs/architecture.md) | Processes, data model, permissions |
| [Protocol](docs/protocol.md) | Messages of the live game |
| [Screens](docs/screens.md) | Every screen and its states |
| [Decisions](docs/decisions.md) | What was chosen, and why |
| [Launch review](docs/launch-review.md) | Load, restore, security and accessibility tests |

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## Licence

The code is free software: [GNU Affero General Public License, version 3](LICENSE). Copyright (C) 2026 HOSSEIN KAZEMPOUR.

If you change the code and let people use it on a website, you must offer them your version of the code. Write its address in **Réglages du site → Identité et contact**; the link is at the bottom of every page.

Pictures, photos, font and questions have their own licences: see [LICENSES.md](LICENSES.md). This repository holds 30 sample questions, one for each topic. The complete set used by the original site is not included.
