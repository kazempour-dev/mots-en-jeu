# Launch review

Phase 6, done on 2026-12-26 on the laptop, against the real production stack (`compose.prod.yaml`) with HTTPS. No server was involved.

## Load test

Production stack limited to 4 processor threads of an Intel i5-13420H. The players ran on the other threads: real HTTPS pages, one connection each, real WebSockets. 6 questions per game (`qcm`, `texte`, `ordre`), and everyone answers at a random moment within 5 seconds. One answer in ten is sent twice on purpose.

| Scenario | Answers | Lost, duplicated or changed | Confirmed, median | Confirmed, 95 % | Slowest |
|---|---|---|---|---|---|
| **Target** | | **0** | | **< 300 ms** | |
| 1 game × 200 players | 1200 | 0 | 11 ms | **22 ms** | 177 ms |
| 8 games × 25 players | 1200 | 0 | 12 ms | **30 ms** | 107 ms |
| 1 × 200, everyone within 1 second | 1200 | 0 | 27 ms | 105 ms | 243 ms |
| 1 × 200, only 2 threads of one core | 1200 | 0 | 10 ms | 22 ms | 268 ms |
| 8 × 25, only 2 threads of one core | 1200 | 0 | 11 ms | 54 ms | 182 ms |

- With 1 × 200, a new question reaches 95 % of the phones in 240 ms, and the result in 355 ms.
- 200 pupils joining within 5 seconds from one address: 148 ms (95 %), nobody blocked. All within 1 second: about 2 seconds of waiting, nobody refused.
- Highest memory seen: 257 MB for `web`, 147 MB for PostgreSQL. 4 cores and 8 GB (A6) are more than enough; 2 cores and 4 GB would do for this site alone.

**Limits of this test.** The laptop's processor is probably faster than one of a rented server, and the network delay of a school is not included (often 20 to 100 ms). Run it again on the server before the first lesson, if the owner agrees, in a separate stack.

To repeat it, from a copy of the project: fill `.env` from `.env.prod.example` with `SITE_ADDRESS=localhost`, `ALLOWED_HOSTS=localhost`, `PUBLIC_BASE_URL=https://localhost:8443`, `TRUSTED_PROXY_COUNT=1` and `COMPOSE_FILE=compose.prod.yaml:tests/load/compose.load.yaml`, then:

```bash
docker compose build && docker compose up -d --wait
tests/load/run.sh 1 200
tests/load/run.sh 8 25
docker compose down -v      # deletes this test stack
```

## Restore test

| Test | Result |
|---|---|
| Restore on an empty stack with another password | Every table and media file identical (checksums), 9 seconds |
| All games and media deleted, then restored in place | Identical again |
| Backup with a damaged file | Refused, site untouched |
| Backup cut short, with valid checksums | Refused, site untouched |
| Backup while the database is stopped | Fails, and old backups are kept |
| Names in a backup (2026-12-28): games finished 1, 14, 16 and 29 days ago | In the restored site, the last two show `Joueur 1`; the live site was not changed; the temporary copy is deleted |

## Rehearsal of the deployment guide

Followed from an empty folder on the laptop: code sent with `git push`, installation, first administrator, import of the 150 questions, start of a game in a browser, backup, update, return to the previous version, restore, restart of everything. The connection behind an existing nginx was tested as well, with a complete game of 30 players.

During an update, the site is replaced by a French message for about 6 seconds, and refuses connections for about 1 second. At first the connection was refused the whole time; this was corrected.

Not tested: a real certificate, a real domain, a real email provider, and the CI, which needs a GitHub repository.

## Security review

Based on the OWASP Top 10 and `check --deploy` (no warning).

| Subject | Checked | Result |
|---|---|---|
| Access control | A test lists every address open without an account; other tests try another teacher's objects | OK |
| Cryptography | HTTPS only, HSTS, Secure and HttpOnly cookies, Argon2, tokens stored as hashes | OK |
| Injection | No SQL built from text, no unescaped template value from a user, no `eval`, strict Content Security Policy | OK |
| Configuration | Read-only containers without privileges, no root in the application, only the proxy has a port, unknown host refused | **Corrected**, see below |
| Dependencies | `scripts/audit.sh`, also in CI | 1 known, not reachable |
| Login | Limits cannot be bypassed with a forged `X-Forwarded-For`, tested alone and behind nginx | OK |
| Uploads | Rebuilt images, sandboxed media folder, 10 MB limit before Django | OK |
| WebSocket | Another origin gets 403; size and rate limits | OK |
| Logs | No visitor address in any service, checked after the tests | OK |
| Secrets | None in the Git history | OK |

Corrected in this phase:

1. The password reset answered more slowly for an existing account. The email now leaves in the background.
2. Expired sessions, and import files nobody confirmed, were kept forever. The clock now erases them every hour.
3. The production image contained the tests, the documentation and the question file.
4. Scripts imported each other without a version in their name, so a browser could have mixed old and new files after an update.

Accepted risks:

- **Pillow 13.0.0, CVE-2026-137940.** No corrected version exists yet. It needs `ImageMath` and a TIFF image; the site uses neither. Update as soon as one exists.
- Somebody who sees the PIN can join with invented nicknames. The teacher can remove players and lock the entry.
- A flood from thousands of addresses would need protection from the hosting company.

This is a review by the developer, not an independent penetration test.

## Accessibility review (WCAG 2.2 AA)

| Check | Coverage | Result |
|---|---|---|
| axe, including the size of buttons | Every kind of page and state, at 320 px | No violation |
| Text twice as large, and wide text spacing | Same pages | No sideways scrolling |
| Keyboard only, with visible focus | Complete practice with the three question types; skip link | OK |
| Reduced motion | One rule for the whole site | OK |
| Colour never alone | Letters, shapes and words on choices and results | OK |

**Not tested:** a real screen reader (VoiceOver, TalkBack, NVDA) and real phones. Automatic tools find only part of the problems, so try both before the launch.

## After the lively game (step 2, 2026-12-27)

Measured again on the same laptop, with 8 questions per game including `qcm_image`, a 3-second countdown before each one, and answers spread over 5 seconds.

| Scenario | Answers | Lost, duplicated or changed | Confirmed, median | Confirmed, 95 % | Slowest |
|---|---|---|---|---|---|
| 1 game × 200 players | 1600 | 0 | 11 ms | 21 ms | 171 ms |
| 8 games × 25 players | 1600 | 0 | 12 ms | 32 ms | 107 ms |

- With 1 × 200, a question reaches 95 % of the phones in 246 ms and the result in 444 ms (355 ms before), hidden by the 1.2 second suspense.
- Phone view with the processor slowed down 4 times: 60 frames per second in the lobby, countdown, question, result, ranking and confetti, no long task. Measured in Chromium on the laptop, not on a real cheap phone.
- Student page: 116 KB uncompressed without avatars, of which 9 KB of compressed JavaScript.

## After the images (step 1, 2026-12-27)

All 161 questions show a visual. The 29 last ones were played in a real game: nothing overflows on the big screen (1280 × 720) or on the phone (360 × 720).

| Scenario | Answers | Lost, duplicated or changed | Confirmed, median | Confirmed, 95 % | Slowest |
|---|---|---|---|---|---|
| 1 game × 200 players | 1600 | 0 | 11 ms | 20 ms | 210 ms |
| 8 games × 25 players | 1600 | 0 | 12 ms | 33 ms | 151 ms |

## After the 600 questions (step 3, 2026-12-27)

The 9 files were imported with the normal import: 439 rows accepted, none refused. 600 questions are published, 20 for each of the 30 topics, all with a visual. The 40 riskiest new ones (longest texts, `qcm_image`) were played in a real game: nothing overflows at 1280 × 720 or 360 × 720. No human teacher has read them yet.

| Scenario | Answers | Lost, duplicated or changed | Confirmed, median | Confirmed, 95 % | Slowest |
|---|---|---|---|---|---|
| 1 game × 200 players | 1600 | 0 | 11 ms | 22 ms | 208 ms |
| 8 games × 25 players | 1600 | 0 | 12 ms | 33 ms | 147 ms |

## Before the open-source release (2026-12-28)

Made from a fresh clone of the public copy, on the same laptop.

| Check | Result |
|---|---|
| Installation guide followed step by step: start, pictures, first account, import of the 30 questions, test email | OK, in the development stack. Docker already had some layers of the images |
| `scripts/check.sh` and the browser tests in the fresh clone | 464 and 19 tests passed |
| Production stack with HTTPS, `check --deploy`, backup | OK |
| `scripts/audit.sh` | 1 known, not reachable (Pillow, above) |
| Secrets, private addresses and unpublished questions in the public copy | None found |

| Scenario | Answers | Lost, duplicated or changed | Confirmed, median | Confirmed, 95 % | Slowest |
|---|---|---|---|---|---|
| 1 game × 200 players | 1600 | 0 | 7 ms | 15 ms | 240 ms |
| 8 games × 25 players | 1600 | 0 | 7 ms | 42 ms | 154 ms |

Still not tested: a real server, domain, certificate, email provider, phones and school network.

## On the real server (2026-12-28)

Hetzner CX23 in Nuremberg: 2 shared cores, 4 GB. The load test ran in a separate stack next to the live site, then the stack was deleted. The players were on a laptop in another country, behind one SSH tunnel, so each time includes a network delay of 30 to 130 ms.

| Scenario | Answers | Lost, duplicated or changed | Confirmed, median | Confirmed, 95 % | Slowest |
|---|---|---|---|---|---|
| 1 game × 25 players | 200 | 0 | 141 ms | 208 ms | 252 ms |
| 3 games × 25 players | 600 | 0 | 126 ms | 231 ms | 529 ms |
| 8 games × 25 players | 1600 | 0 | 208 ms | 581 ms | 1421 ms |
| 1 game × 200 players | 1600 | 0 | 217 ms | 829 ms | 2234 ms |

- Up to 3 classes at once, the target of 300 ms is met. With 200 players nothing is lost, but the target is not met, and 200 people who join in the same second wait about 13 seconds. For that, take 4 cores.
- The first run failed: the Redis client refuses more than 100 connections by default, so some of 200 players lost their connection when they joined. Corrected (`max_connections`), with a test.

## Redesign (2026-12-28, checked on the laptop, then deployed)

| Check | Result |
|---|---|
| `scripts/check.sh` | 466 tests passed, coverage 97 % |
| Browser tests, with the axe check of contrast (WCAG AA) on each screen they visit | 19 passed |
| `scripts/audit.sh` | 1 known, not reachable (Pillow, above) |
| Pictures: 66 new photos, licence CC0 read on each original page, at most 60 KB | OK |
| `update_questions` on the laptop database | 600 questions kept, 347 corrected, none starts with « Complétez » or « Remettez » any more |
| A game of 6 real questions (all kinds except pictures), at 1920 × 1080, 1280 × 720, 360 × 720 and 360 × 640 | Played to the podium |
| Style sheets, font and scripts of the student page, compressed | 68 KB |

- On a 640 px high phone, a long question with a picture still needs a short scroll to reach the last button.
- On the 1280 × 720 screen, a result with long answers is 16 px too high: the explanation stays visible.
- On the real site after the update: 600 questions, 347 corrected, 66 photos added; pages and a practice round checked in a browser, no error. No live game was played there with this version.
- Not tested: real phones, a projector, a screen reader. No teacher has checked the choice of the photos.
