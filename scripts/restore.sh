#!/bin/sh
# Replace the content of the site with a backup. The current database is renamed, not deleted.
# Usage: scripts/restore.sh BACKUP_FOLDER
set -eu
cd "$(dirname "$0")/.."
backup=${1:?Usage: scripts/restore.sh BACKUP_FOLDER}
old=before_restore_$(date -u +%Y%m%d%H%M%S)

(cd "$backup" && sha256sum -c SHA256SUMS)
echo "The site stops, and its content is replaced with: $backup"
printf 'Type "restore" to continue: '
read -r answer
[ "$answer" = restore ] || { echo "Nothing was changed."; exit 1; }

in_database() { docker compose exec -T postgres sh -euc "$1"; }

docker compose up -d --wait postgres
in_database 'dropdb -U "$POSTGRES_USER" --if-exists restoring
             createdb -U "$POSTGRES_USER" restoring'
# Until this succeeds, the site has not been touched.
docker compose exec -T postgres sh -c \
    'pg_restore -U "$POSTGRES_USER" --exit-on-error --no-owner --dbname=restoring' \
    < "$backup/database.dump" \
    || { in_database 'dropdb -U "$POSTGRES_USER" restoring'; echo "Nothing was changed."; exit 1; }

# The proxy keeps running and tells visitors to wait.
docker compose stop web clock
in_database 'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 --single-transaction \
    -c "ALTER DATABASE \"$POSTGRES_DB\" RENAME TO '"$old"'" \
    -c "ALTER DATABASE restoring RENAME TO \"$POSTGRES_DB\""'
docker compose run --rm --no-deps -T web tar -C /app/media -xf - < "$backup/media.tar"
docker compose up -d --wait
echo "Restored. Check the site, then delete the previous database, which still holds personal data:"
echo "  docker compose exec postgres sh -c 'dropdb -U \"\$POSTGRES_USER\" $old'"
