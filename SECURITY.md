# Security

## Report a vulnerability

**Please do not open a public issue.** Use the private form of GitHub: tab **Security**, then **Report a vulnerability**. English and French are welcome.

Describe the steps, the version (commit) and what an attacker could do. Test only on your own installation, never on a site used by a class, and never with real student data.

This project is maintained by one person. You can expect a first answer within about a week. Please give time for a correction before you publish the details.

## Versions

Only the latest version of the branch `main` is corrected.

## If you host the site

- Put new long random values in `SECRET_KEY` and `POSTGRES_PASSWORD`. The values of `.env.example` are public and only for a laptop.
- Keep `.env` and the backups private. They are never in Git.
- Use `compose.prod.yaml` with HTTPS, as in [docs/deployment.md](docs/deployment.md). Never open the development version to the internet.
- Update every month and run `scripts/audit.sh`.

## What protects the site

- A page or a WebSocket that does not declare a role is closed to everybody. `tests/test_access.py` opens every address with every role.
- Administrators sign in with a password and a code from an app. Teachers can choose to.
- Pictures and sounds are written again before they are stored, and lose their metadata.
- The images and the actions of GitHub are pinned by digest. An audit of the dependencies runs every week.

What was decided, and the risks that remain: [docs/decisions.md](docs/decisions.md).
