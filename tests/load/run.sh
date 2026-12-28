#!/bin/sh
# Load test of a production stack that runs on this laptop. It creates dummy data in that stack,
# so never use it on the real site.
# Usage, from the folder of the stack: tests/load/run.sh GAMES PLAYERS [SPREAD_SECONDS]
set -eu
games=$1 players=$2 spread=${3:-5}
url=${LOAD_URL:-https://localhost:8443}
export LOAD_PASSWORD="Charge-test-2026"
folder=$(mktemp -d)
trap 'rm -rf "$folder"' EXIT

in_site() { docker compose exec -T "$@"; }

echo "== $games game(s) of $players players, everyone answers within $spread s"
in_site -e LOAD_PASSWORD -e LOAD_GAMES="$games" web \
    python manage.py shell -c "$(cat tests/load/prepare.py)" | tail -n 1 > "$folder/games.json"
docker run --rm -i --network host --cpuset-cpus "${LOAD_CPUS:-4-11}" --user "$(id -u)" \
    -v "$PWD/tests/load:/load:ro" -v "$folder:/output" "${LOAD_IMAGE:-quiz-francais-tools}" \
    python /load/players.py --url "$url" --insecure --password "$LOAD_PASSWORD" \
    --players "$players" --spread "$spread" --output /output/confirmed.json < "$folder/games.json"
in_site web python manage.py shell -c "$(cat tests/load/verify.py)" \
    < "$folder/confirmed.json" | tail -n 1
