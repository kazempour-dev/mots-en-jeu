#!/bin/sh
# Save the database and the media files of the production site, then delete old backups.
# Changes nothing in the site, which keeps running. Settings: BACKUP_DIR, BACKUP_DAYS.
set -eu
umask 077
cd "$(dirname "$0")/.."
setting() { sed -n "s/^$1=//p" .env | tail -n 1; }

folder=${BACKUP_DIR:-$(setting BACKUP_DIR)}; folder=${folder:-backups}
days=${BACKUP_DAYS:-$(setting BACKUP_DAYS)}; days=${days:-14}
name=$(date -u +%Y-%m-%dT%H%M%SZ)
# Hidden until it is complete, so that an interrupted backup is never taken for a good one.
partial=$folder/.$name.partial
mkdir -p "$partial"
in_database() { docker compose exec -T postgres sh -euc "$1"; }
drop_copy='rm -f /tmp/copy.dump; dropdb -U "$POSTGRES_USER" --if-exists --force backup_copy'
trap 'rm -rf "$partial"; in_database "$drop_copy" || true' EXIT

# Names must disappear from backups on the same day as from the site. So the backup is made from
# a copy, where the names that would become too old before the backup is deleted are removed now.
in_database "$drop_copy"
in_database 'createdb -U "$POSTGRES_USER" backup_copy
             pg_dump -U "$POSTGRES_USER" --format=custom --file=/tmp/copy.dump "$POSTGRES_DB"
             pg_restore -U "$POSTGRES_USER" --exit-on-error --dbname=backup_copy /tmp/copy.dump'
docker compose exec -T -e POSTGRES_DB=backup_copy web \
    python manage.py anonymise_backup --days "$days"
in_database 'pg_dump -U "$POSTGRES_USER" --format=custom backup_copy' > "$partial/database.dump"
docker compose exec -T web tar -C /app/media -cf - . > "$partial/media.tar"

# Stops here if one of the files cannot be read again.
docker compose exec -T postgres pg_restore --list < "$partial/database.dump" > /dev/null
tar -tf "$partial/media.tar" > /dev/null
(cd "$partial" && sha256sum database.dump media.tar > SHA256SUMS)
mv "$partial" "$folder/$name"

# Reached only after a good backup: if backups fail, the old ones stay.
find "$folder" -mindepth 1 -maxdepth 1 -type d -name '20*Z' -mmin "+$((days * 1440))" \
    -exec rm -rf {} +
echo "Backup ready: $folder/$name ($(du -sh "$folder/$name" | cut -f1))"
