# Contributing

Thank you for your help. Issues and pull requests may be written in English or French.

## Report a problem

Say what you did, what you expected and what happened, with the browser and the device. **Never add a student's name, a real class or a screenshot that shows one.** For a security problem, read [SECURITY.md](SECURITY.md) instead.

## Change the code

1. Open an issue first for anything larger than a small correction.
2. Install the site: [docs/installation.md](docs/installation.md).
3. Read [docs/architecture.md](docs/architecture.md) and [docs/decisions.md](docs/decisions.md).
4. Run the checks before you send your work:

```bash
docker compose run --rm tools scripts/check.sh   # format, lint, types, migrations, settings, tests
docker compose run --rm e2e                      # browser and accessibility tests
docker compose run --rm tools scripts/audit.sh   # known vulnerabilities, needs the internet
git config core.hooksPath .githooks              # once: quick checks before each commit
```

### Rules

- Code, comments and documents in English. Every text of the site in simple French.
- Writes in `services.py`, complex reads in `selectors.py`, thin views. Scoring, answer checking and state changes are pure Python in `domain/`.
- The server alone decides time, state, correctness and score. Nothing about the answer leaves the server before the question closes.
- No inline script or style, no file from another site.
- A new screen works with a keyboard, at 320 px, and with reduced motion.
- Tests use dummy data only, such as `Question test 1`.
- After a change in `pyproject.toml`: `docker compose run --rm tools uv lock`, then build the images again.

## Add pictures or questions

Only your own work, or a source whose licence allows it. Give the author, the licence and the original page. No logo, no recognisable private person. Pictures: OpenMoji, CC0 or public domain, at most 60 KB, listed in `content/pictures/pictures.csv`.

## Licence of your work

Your code is published under the AGPL-3.0, and your questions under CC BY-SA 4.0. Only send work that you have the right to share. You keep your copyright.
