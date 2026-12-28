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

What was checked, and the risks that remain: [docs/launch-review.md](docs/launch-review.md).
