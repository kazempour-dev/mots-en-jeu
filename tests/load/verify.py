"""Compare the database with what the players received. Run inside `manage.py shell`."""

import json
import sys
from collections import Counter
from typing import Any

from apps.games.models import Answer, Game, Player


def verify(confirmed: list[list[Any]]) -> None:
    expected = {(game, name, position): value for game, name, position, value in confirmed}
    game_ids = {game for game, *_ in expected}
    fields = (
        "participation__question__game__public_id",
        "participation__player__nickname",
        "participation__question__position",
        "value",
    )
    answers = Answer.objects.filter(participation__question__game__public_id__in=game_ids)
    rows = [((str(row[0]), row[1], row[2]), row[3]) for row in answers.values_list(*fields)]
    count = Counter(key for key, _ in rows)
    saved = dict(rows)
    players = Player.objects.filter(game__public_id__in=game_ids)
    wrong_scores = sum(
        player.score != sum(item.points or 0 for item in player.participations.all())
        for player in players
    )
    result = {
        "confirmed answers": len(confirmed),
        "answers in the database": len(rows),
        "lost": sum(key not in saved for key in expected),
        "duplicated": sum(n > 1 for n in count.values()),
        "changed": sum(key in saved and saved[key] != value for key, value in expected.items()),
        "players with a wrong total": wrong_scores,
        "games finished": Game.objects.filter(public_id__in=game_ids, state="FINISHED").count(),
    }
    print(json.dumps(result))


verify(json.load(sys.stdin))
