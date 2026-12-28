#!/bin/sh
# Every check that must pass before a commit is pushed. Runs inside the tools container.
set -eu

echo "== Format";      ruff format --check .
echo "== Lint";        ruff check .
echo "== Types";       mypy .
echo "== Migrations";  python manage.py makemigrations --check --dry-run
echo "== Deployment settings"
SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(60))") \
DEFAULT_FROM_EMAIL=noreply@example.test \
    python manage.py check --deploy --fail-level WARNING --settings config.settings.prod
echo "== Tests";       pytest --cov --cov-report=term
