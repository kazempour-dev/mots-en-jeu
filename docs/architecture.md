# Architecture

All apps are built. Deployment is described in `docs/deployment.md`.

## Overview

```mermaid
flowchart LR
    S[Student phone] --> P[proxy: Caddy]
    T[Teacher and big screen] --> P
    P --> W[web: Django and Channels]
    W --> DB[(PostgreSQL)]
    W --> R[(Redis)]
    C[clock: deadline process] --> DB
    C --> R
```

| Process | Role |
|---|---|
| `proxy` | Production only: HTTPS, static files, media files, page shown during an update |
| `web` | HTTP pages and WebSockets, 2 workers |
| `clock` | Sends each question at the end of its countdown, closes it on time, checks the 5-second grace, ends idle games; every hour, anonymises old games and erases expired sessions and import files |
| `postgres` | The only source of truth |
| `redis` | Live messages, player presence, rate limits. Losing it never loses an answer or a score |

If the server already hosts other sites, their proxy stands in front of `proxy` and keeps ports 80 and 443 (D69).

Production runs `compose.prod.yaml`: containers without privileges, read-only file system, limited memory. `migrate` updates the database, then stops. Static files are copied into the proxy image at build time, so they always match the application. Each file name contains a hash of its content.

## Versions

Checked on PyPI and endoflife.date on 2026-12-25. Exact versions are pinned in `uv.lock`.

| Component | Version | Note |
|---|---|---|
| Python | 3.13 | `channels_redis` metadata mentions tests up to 3.13 |
| Django | 5.2 LTS (5.2.20) | Supported until April 2028. 6.2 LTS is planned for April 2027 |
| Channels / channels_redis | 4.3.2 / 4.3.0 | |
| Uvicorn | 0.58.0 | ASGI server |
| Psycopg | 3.3.11 | |
| Pydantic | 2.14.4 | WebSocket message schemas |
| PostgreSQL | 18 | |
| Redis | 8.12 | |
| Other runtime | argon2-cffi, Pillow, segno | Passwords, image checks, QR codes |
| Caddy | 2.11.9 | Production proxy |
| Development | uv, Ruff, mypy, django-stubs, pytest, Playwright, axe, aiohttp (load test) | No Node.js needed |

## Django apps

| App | Responsibility | May depend on |
|---|---|---|
| `core` | Site settings, public pages, design base, rate limits | none |
| `accounts` | Users, roles, invitations, dashboard | `core`; the first steps also read `classrooms`, `quizzes`, `games` |
| `classrooms` | Classes | `accounts` |
| `questions` | Topics, sources, media, bank, error reports, import | `accounts`, `core` |
| `quizzes` | Quizzes and sharing | `questions` |
| `games` | Live game, protocol, clock | `quizzes`, `classrooms`, `core` |
| `practice` | Free practice | `questions` |
| `reports` | Statistics and export | `games`, `classrooms` |
| `community` | Contributions of members, corrections, history, moderation | `questions`, `quizzes`, `practice`, `accounts` |

Rules:

- `services.py` holds writes and transactions; `selectors.py` holds complex reads. Views, forms and consumers only validate, call and render.
- Pure modules with no Django import: everything in a `domain` folder.
- `core` never imports another app at runtime, only for type checking.
- Live messages are sent only after the transaction commits.

## Data model

Changes from the initial list: added `QuizShare`, `ErrorReport`, `Participation` and `BlockedWord`.
`Participation` is one row per player and question, created when the question opens. It records who could answer, so accuracy, team averages and reports also handle missing answers. `Answer` keeps only what the player sent.

```mermaid
erDiagram
    User ||--o{ Invitation : sends
    User ||--o{ Classroom : owns
    User ||--o{ Quiz : owns
    User ||--o{ ImportJob : starts
    Topic ||--o{ Question : groups
    Source ||--o{ Question : credits
    MediaFile |o--o{ Question : illustrates
    Question ||--o{ Choice : has
    Question ||--o{ AcceptedAnswer : has
    Question ||--o{ ErrorReport : receives
    Quiz ||--o{ QuizQuestion : contains
    Question ||--o{ QuizQuestion : used_in
    Quiz ||--o{ QuizShare : shared_by
    User ||--o{ QuizShare : receives
    User ||--o{ Game : runs
    Classroom |o--o{ Game : linked_to
    Quiz |o--o{ Game : origin
    Game ||--o{ GameQuestion : copies
    Game ||--o{ Team : has
    Game ||--o{ Player : has
    Team |o--o{ Player : groups
    GameQuestion ||--o{ Participation : concerns
    Player ||--o{ Participation : takes
    Participation ||--o| Answer : receives
    User ||--o{ Item : writes
    Item ||--o{ Version : keeps
    Version }o--|| Content : shows
    Item ||--o{ Proposal : receives
    Proposal ||--o{ Vote : needs
    Item ||--o{ Comment : has
    Item ||--o{ SeriousReport : receives
```

`SiteSettings` and `BlockedWord` stand alone.

| Entity | Main fields |
|---|---|
| User | email (login), name, role `contributor`, `teacher`, `admin` or `owner` (a single one, always active), active, method, key and date of the two-step login. `EmailCode` holds the hash of the code sent by email, `TrustedDevice` the browsers that skip it for 30 days |
| RecoveryCode | user, hash of the code, used date |
| Invitation | email, role, token hash, expiry, used date, sender |
| Classroom | name, school year, teacher |
| Topic | name, active, illustration |
| Source | name, original content or not, default licence, attribution and URL |
| MediaFile | kind, random stored name, original name, alternative text, author, licence, original page, size, content hash, in the library of the site or private |
| Question | external id, type, level, topic, statement, strict accents, explanation, time limit, image, audio, collection (`official`, `teacher`, `community`), owner, source, licence, attribution, source URL, modified flag, status, fingerprint for duplicates, last editor |
| Choice | question, position, text, correct flag, image for a `qcm_image` |
| AcceptedAnswer | question, position, text. For `ordre`, one row per word, in the right order |
| ErrorReport | question, comment, closed at, closed by. No student identity |
| ImportJob | user, file text (erased after confirmation), status, rejected rows, count |
| Quiz / QuizQuestion / QuizShare | title and owner / position / recipient teacher |
| Game | anonymised date, public id, PIN, teacher, classroom, quiz, number of teams, state, state version, current question, entry locked, test or not, score weights, last activity |
| GameQuestion | position, full copy of the question (words already shuffled for `ordre`), image, audio, original question (nullable), opened at (end of the countdown), announced at, deadline, closed at, closing reason |
| ChoicePicture | game question, position, image: the choices of a `qcm_image` |
| Team | game, position, score |
| Player | game, team, nickname, normalised nickname, avatar (unused), token hash, score, removed date, joined at |
| Participation | game question, player, connected at opening, quality, points, feedback. Ranks are computed from scores |
| Answer | participation, submitted value, received at, elapsed milliseconds |
| Registration / EmailChange | address waiting for its link, token hash, expiry; the first also has the public name and the hashed password |
| Content / ContentPicture | one immutable state of a question or resource, and its library pictures |
| Item / Version | author, current version, hidden date and reason / number, content, author, reason, origin |
| Proposal / Vote | correction with its base version and status / one voter |
| Comment | text, type when it is an objection, closed and hidden dates |
| SeriousReport | item and version, or comment; reporter, reason, outcome |
| SiteSettings | site name, person in charge, contact, address of the source code, host, email service, legal texts and the date of their last change, three weights, retention days |

### Rules enforced by the database

| Rule | Mechanism |
|---|---|
| One answer per player and question | Unique (`player`, `game_question`) on Participation; one-to-one Answer |
| Unique nickname in a game | Unique (`game`, `normalised nickname`) |
| Unique PIN among active games | Unique `pin` where state is not `FINISHED` |
| At most one correct choice | Unique `question` where `correct` is true |
| `id_externe` unique within a source | Unique (`source`, `external_id`) when present |
| Unique positions | Unique (`quiz`, `position`), (`game`, `position`), (`question`, `position`) |
| Time limit 5 to 120, quality 0, 0.5 or 1, points 0 to 1000 | Check constraints |
| Weights total 1000, on settings and on each game | Check constraints |
| A single settings row | Check constraint on the primary key |
| Published question has licence and attribution | Check constraint |
| History of the community never changes, nobody votes for themselves | Triggers |
| No duplicate in the community, one vote per person | Unique constraints |

"At least one correct choice" spans several rows, so the publishing service checks it.
Main indexes: open deadlines (state, deadline), bank filters (status, level, topic), games by teacher and date.

## Key mechanisms

### Importing questions

The file text is stored in `ImportJob`, and the preview analyses it again each time it is shown.
Confirming locks the job, waits for any other import, analyses once more, then saves everything in one transaction. Confirming twice, or two files at once, therefore cannot create duplicates.

### Media files

Images are decoded and saved again, which removes metadata such as the place of a photo and turns them into WebP files of at most 60 KB. Audio files are recognised by their first bytes. Files get random names. The drawings and photos of `content/pictures` come with the project, some as SVG files; `load_pictures` adds them to the library. Django serves them in development only; the proxy does it in production, sandboxed.

### Closing a question

Closing by the deadline, by everyone having answered and by the teacher all use one service:

1. Lock the game row.
2. If the state is not `QUESTION_OPEN` or the question has changed, stop without error.
3. Grade the answers, compute points, scores and ranks, and save them.
4. Change the state, increase the state version, commit.
5. Announce the result.

`clock` looks every 100 ms for questions whose deadline passed more than 500 ms ago. Two clocks or two simultaneous closings are safe: the second finds the work done. Five times a second it also closes the questions that nobody is missing from any more: everyone has answered, or has left. Only the clock does this check, because one check after each answer slowed down 8 simultaneous classes.

The new state of all players is read in a few queries by the process that made the change, and travels with the message. Each connection picks its own part, so a question that ends costs the same number of queries for 5 or 200 players.

Saving an answer takes a shared lock on the game row. Answers do not block each other, and none can be added while the question closes.

### Presence

Each connection is recorded in Redis and refreshed by a ping every 5 seconds. A player is disconnected when the socket closes or after 10 seconds without a ping; the 5-second grace then starts. After a restart, presence rebuilds itself as clients reconnect.

### Score

Computed with exact fractions, never floating point, so half up is exact. Inputs: quality, elapsed milliseconds, limit, total quality, number of participations, weights saved with the game.

### Reports

Rates are computed on request from `Participation`, in SQL, and never stored. The rules are D24 and D54 to D56 in `docs/decisions.md`. `reports` only reads; it reuses `games_of`, so permissions are the same as for games.

### Anonymisation

Every hour, `clock` looks for games finished longer ago than the retention period. For each one, in one transaction, it replaces the nicknames, erases typed answers and stores the date. Scores and success rates do not change.

### Backups

`scripts/backup.sh` saves the database and the media files without stopping the site. The dump comes from a temporary copy, in which `anonymise_backup` removes the sessions and every name that would pass the retention period before the backup is deleted. `scripts/restore.sh` prepares the restored database next to the current one, then exchanges their names.

### Free practice

The browser keeps the last choice and, after « Oui », the results of each topic (`static/js/memory.js`); the server never receives them.

A run lives only in the visitor's session: question identifiers, qualities and the current answer. It expires with the session after 12 hours. Each page is rendered by the server; JavaScript is only needed for `ordre` and the accent buttons. A form carries its question number, so sending it twice changes nothing.

## Permissions

| Resource | Member (`contributor`) | Teacher | Administrator | Owner |
|---|---|---|---|---|
| Classes, reports by player, exports, mode `Évaluation` | No | Own only | All | All |
| Games | Own: 1 at a time, 5 a day, 40 players (settings). General results without names | Own, up to 200 players | All, and stop any game | Same, and stop the games of members with one switch |
| Quizzes | Own only. Drawn by the site, plus own and community questions | Own; shared ones can be viewed, played and copied | All | All |
| Official questions | Level, topic and type only, outside a game | Search while building a quiz, one answer at a time, report an error | Create, edit, publish, archive | Same |
| Private questions | Own only, 60 new ones a day, pictures of the site only | Own only; those of a shared quiz can be read and played | Own, and those inside quizzes, read only | Same |
| Community | Read and write once the rules are accepted | Same, and add a question to an own quiz | Same, and moderate | Same, and open the registrations |
| CSV import | No | Private questions | Official questions | Same |
| Media library | No | Library of the site and own files | Library of the site | Same |
| Requests of teachers | Ask | – | Accept or refuse | Same, and the list of school domains |
| Topics, sources, users, settings, blocked words | No | No | Yes | Yes |
| Administrators | No | No | No | Appoint, remove, deactivate |
| Django admin | No | No | Yes, accounts are read-only there | Same |

A view declares its role with a decorator of `core.permissions`, and `AccessMiddleware` closes any page that declares nothing. `core.websockets` does the same for consumers. Administrators must also have passed the two-step login in this session.

Selectors always start from what the user may see, so another teacher's object returns 404. Each rule has a test.

### Verified teachers and games of members

An account becomes `teacher` by invitation, by the exact domain of its confirmed address (`SiteSettings.teacher_domains`, never a subdomain), or by the decision of an administrator on a `TeacherRequest`. A new address needs a new check: until then the account is a member again and keeps its classes. `games/services/limits.py` holds every limit, under a lock on the account. `Game.is_by_member` is written once at the start; a constraint forbids it a class or the mode `Évaluation`. When 250 players are connected, members start no game and their games accept nobody new, so classes come first. A player reports a game with its cookie (`GameReport`, one for each player); the first report sends an email to the administrators.

### Games without an account

`games/views/guest.py` and `GuestHostConsumer` are public. Both look the game up with `find_guest_game`, which only knows games without a teacher, by the number in the session of the browser. `games_of` never returns these games, so no report, list or export shows them. `check_guest_game` locks the settings, so that visitors enter one at a time. `erase_guest_games` deletes them completely.

## Security and privacy

- HTTPS, Secure and HttpOnly cookies, CSRF protection, strict Content Security Policy without inline scripts, no page inside a frame except a test game on this site, WebSocket origin check, Argon2.
- Invitation and player tokens are random and stored only as hashes. PINs come from Python's `secrets`.
- Uploads are checked by real content, renamed and served with a fixed content type.
- CSV export neutralises cells starting with `=`, `+`, `-`, `@`, tab or carriage return.
- Proxy and application logs keep no visitor address.
- The address used by rate limits is the one seen by our outermost proxy (`TRUSTED_PROXY_COUNT`), so it cannot be forged.
- Secrets and the domain come from environment variables. `.env` is never in Git.

## Local development

Docker Compose runs `web`, `clock`, `postgres`, `redis` and a local test mailbox. Phones on the same Wi-Fi reach the laptop through its local address, set in `.env`, which the QR code also uses. Secure cookies are turned off only in the development settings.
