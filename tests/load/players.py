"""Many players in real games, through HTTPS and WebSockets, exactly like browsers.

Reads the games made by `prepare.py` on standard input. See `run.sh`.
"""

import argparse
import asyncio
import json
import random
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import aiohttp

PING_INTERVAL = 5
CSRF = re.compile(r'name="csrfmiddlewaretoken" value="([^"]+)"')


class Measures:
    def __init__(self) -> None:
        self.durations: dict[str, list[float]] = {
            "answer confirmed": [],
            "page and join": [],
            "question displayed": [],
            "result displayed": [],
        }
        self.confirmed: list[list[Any]] = []
        self.errors: list[str] = []

    def add(self, name: str, seconds: float) -> None:
        self.durations[name].append(seconds * 1000)

    def print(self) -> None:
        print(f"{'milliseconds':22}{'count':>7}{'median':>9}{'95 %':>9}{'99 %':>9}{'max':>9}")
        for name, values in self.durations.items():
            if len(values) > 1:
                cuts = statistics.quantiles(values, n=100, method="inclusive")
                row = (statistics.median(values), cuts[94], cuts[98], max(values))
                print(f"{name:22}{len(values):>7}" + "".join(f"{value:>9.0f}" for value in row))
        print(f"errors: {len(self.errors)}", *sorted(set(self.errors))[:10], sep="\n  ")


async def post_form(
    session: aiohttp.ClientSession, path: str, data: dict[str, str], expected_url: str
) -> None:
    async with session.get(path) as page:
        token = CSRF.search(await page.text())
    if not token:
        raise RuntimeError(f"{path}: no form, status {page.status}")
    # Django checks where an HTTPS form comes from.
    headers = {"Referer": str(page.url)}
    form = data | {"csrfmiddlewaretoken": token[1]}
    async with session.post(path, data=form, headers=headers) as response:
        await response.read()
        if expected_url not in response.url.path:
            raise RuntimeError(f"{path}: refused, status {response.status}")


async def send(socket: aiohttp.ClientWebSocketResponse, kind: str, data: dict[str, Any]) -> None:
    await socket.send_json({"v": 1, "type": kind, "data": data})


async def ping(socket: aiohttp.ClientWebSocketResponse) -> None:
    await asyncio.sleep(random.uniform(0, PING_INTERVAL))
    while not socket.closed:
        await send(socket, "ping", {"client_time": time.time() * 1000})
        await asyncio.sleep(PING_INTERVAL)


def choose_value(question: dict[str, Any]) -> Any:
    match question["type"]:
        case "qcm" | "qcm_image":
            return random.randint(1, len(question["choices"]))
        case "ordre":
            return random.sample(range(1, len(question["choices"]) + 1), len(question["choices"]))
        case _:
            return random.choice(["réponse 1", "reponse 1", "autre"])


class Player:
    def __init__(self, game: dict[str, str], number: int, options: argparse.Namespace) -> None:
        self.game = game
        self.name = f"Eleve {number}"
        self.options = options

    async def play(self, base_url: str, measures: Measures, ready: asyncio.Semaphore) -> None:
        await asyncio.sleep(random.uniform(0, self.options.spread))
        # One connection pool each, because every phone opens its own connection.
        async with aiohttp.ClientSession(
            base_url, connector=aiohttp.TCPConnector(ssl=not self.options.insecure)
        ) as session:
            started = time.perf_counter()
            page = f"/rejoindre/{self.game['pin']}/"
            await post_form(session, page, {"nickname": self.name}, "/jeu/")
            measures.add("page and join", time.perf_counter() - started)
            async with session.ws_connect(
                f"/ws/jeu/{self.game['id']}/", headers={"Origin": base_url}
            ) as socket:
                beat = asyncio.create_task(ping(socket))
                try:
                    await self.follow(socket, measures, ready)
                finally:
                    beat.cancel()

    async def follow(
        self,
        socket: aiohttp.ClientWebSocketResponse,
        measures: Measures,
        ready: asyncio.Semaphore,
    ) -> None:
        sent: dict[int, tuple[float, Any]] = {}
        version = 0
        opened: set[int] = set()
        tasks = set()
        async for message in socket:
            received = time.time()
            content = json.loads(message.data)
            data = content["data"]
            if content["type"] == "error":
                measures.errors.append(data["code"])
            elif content["type"] == "answer.accepted":
                position = data["question"]
                if position in sent:
                    moment, value = sent.pop(position)
                    measures.add("answer confirmed", time.perf_counter() - moment)
                    measures.confirmed.append([self.game["id"], self.name, position, value])
            elif content["type"] == "state" and self.is_new(data, version, opened):
                if version == 0:
                    ready.release()
                version = data["version"]
                delay = received - data["server_time"] / 1000
                if data["state"] == "FINISHED":
                    break
                if data["state"] == "QUESTION_CLOSED":
                    measures.add("result displayed", delay)
                if self.can_play(data):
                    opened.add(data["position"])
                    measures.add("question displayed", delay)
                    task = asyncio.create_task(self.answer(socket, data["question"], sent))
                    tasks.add(task)
        for _ in sent:
            measures.errors.append("answer never confirmed")

    @staticmethod
    def can_play(data: dict[str, Any]) -> bool:
        is_open = data["state"] == "QUESTION_OPEN" and data["question"]
        return bool(is_open and data["me"]["is_playing"])

    @staticmethod
    def is_new(data: dict[str, Any], version: int, opened: set[int]) -> bool:
        """The question follows its countdown without a new version."""
        is_reveal = data["state"] == "QUESTION_OPEN" and data["position"] not in opened
        return bool(data["version"] > version or (is_reveal and data["question"]))

    async def answer(
        self,
        socket: aiohttp.ClientWebSocketResponse,
        question: dict[str, Any],
        sent: dict[int, tuple[float, Any]],
    ) -> None:
        await asyncio.sleep(random.uniform(0, self.options.spread))
        value = choose_value(question)
        sent[question["position"]] = (time.perf_counter(), value)
        data = {"question": question["position"], "value": value}
        await send(socket, "answer.submit", data)
        if random.random() < 0.1:
            # Like a browser that lost the confirmation and tries again.
            await send(socket, "answer.submit", data)


async def host(
    session: aiohttp.ClientSession,
    base_url: str,
    game: dict[str, str],
    ready: asyncio.Semaphore,
    options: argparse.Namespace,
) -> None:
    """The teacher: start when everyone is there, then move on as soon as possible."""
    path = f"/ws/pilotage/{game['id']}/"
    async with session.ws_connect(path, headers={"Origin": base_url}) as socket:
        beat = asyncio.create_task(ping(socket))
        version = 0
        async for message in socket:
            content = json.loads(message.data)
            data = content["data"]
            if content["type"] != "state" or data["version"] <= version:
                continue
            version = data["version"]
            command = {"state_version": version}
            match data["state"]:
                case "LOBBY":
                    for _ in range(options.players):
                        await ready.acquire()
                    await send(socket, "game.start", command)
                case "QUESTION_CLOSED" | "LEADERBOARD":
                    await asyncio.sleep(options.pause)
                    await send(socket, "game.next", command)
                case "FINISHED":
                    break
        beat.cancel()


async def main(options: argparse.Namespace) -> bool:
    prepared = json.load(sys.stdin)
    measures = Measures()
    connector = aiohttp.TCPConnector(ssl=not options.insecure)
    async with aiohttp.ClientSession(options.url, connector=connector) as session:
        account = {"username": prepared["email"], "password": options.password}
        await post_form(session, "/connexion/", account, "/espace/")
        jobs = []
        for game in prepared["games"]:
            ready = asyncio.Semaphore(0)
            jobs.append(host(session, options.url, game, ready, options))
            jobs += [
                Player(game, number, options).play(options.url, measures, ready)
                for number in range(1, options.players + 1)
            ]
        async with asyncio.timeout(options.timeout):
            await asyncio.gather(*jobs)
    measures.print()
    await asyncio.to_thread(Path(options.output).write_text, json.dumps(measures.confirmed))
    return not measures.errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--players", type=int, required=True, help="in each game")
    parser.add_argument("--spread", type=float, default=5, help="everyone acts in this time")
    parser.add_argument("--pause", type=float, default=2, help="on each result screen")
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--insecure", action="store_true", help="accept a local certificate")
    parser.add_argument("--output", required=True)
    sys.exit(0 if asyncio.run(main(parser.parse_args())) else 1)
