// The table of the best players or teams, on the big screen and on the phones.

import { countUp, isCalm } from "./effects.js";
import { create, createTile, plural } from "./screen.js";

export function drawRanking(list, rows, canMove) {
  list.hidden = rows.length === 0;
  list.replaceChildren(...rows.map((row) => createRow(row, canMove)));
  if (canMove && !isCalm()) moveRows([...list.children], rows);
}

// The server sends the teams without their last place: each screen remembers it.
export class TeamHistory {
  last = new Map();

  add(teams) {
    const hasMoves = this.last.size > 0;
    const rows = teams.map((team) => {
      const before = this.last.get(team.name);
      return { ...team, previous_rank: before?.rank, previous_score: before?.score };
    });
    this.last = new Map(teams.map((team) => [team.name, team]));
    return { rows, hasMoves };
  }
}

const createOwnMark = (text) => create("small", { text: ` (${text})` });

function createRow(row, canMove) {
  const { rank, nickname, name, colour, score, isOwn, isApart } = row;
  const points = create("strong", { className: "ranking__score", text: plural(score, "point") });
  if (canMove) {
    const write = (value) => plural(value, "point");
    countUp(points, { from: row.previous_score, to: score, delay: 300, write });
  }
  const won = canMove ? row.previous_rank - rank : 0;
  const className = [isOwn && "ranking__own", isApart && "ranking__apart"].filter(Boolean).join(" ");
  return create("li", { "data-rank": rank, className }, [
    create("span", { text: rank, className: "ranking__rank" }),
    ...(nickname ? [createTile(nickname, colour)] : []),
    create("span", { text: nickname ?? name, className: "ranking__name" }, isOwn ? [createOwnMark(nickname ? "toi" : "ton équipe")] : []),
    ...(won ? [createMove(won)] : []),
    points,
  ]);
}

function createMove(won) {
  const places = plural(Math.abs(won), "place");
  return create("span", { className: `ranking__move ranking__move--${won > 0 ? "up" : "down"}` }, [
    create("span", { text: `${won > 0 ? "▲" : "▼"} ${Math.abs(won)}`, "aria-hidden": "true" }),
    create("span", { text: `${won > 0 ? "gagne" : "perd"} ${places}`, className: "visually-hidden" }),
  ]);
}

// Every row starts at its old place, waits a moment, then slides to the new one.
function moveRows(items, rows) {
  const before = rows.filter(({ isApart }) => !isApart).sort((a, b) => a.previous_rank - b.previous_rank);
  const tops = items.map((item) => item.offsetTop);
  items.forEach((item, index) => {
    const { rank, previous_rank: last, isApart } = rows[index];
    const distance = tops[before.indexOf(rows[index])] - tops[index];
    // Newcomers in the first five arrive from below. The row below the table only shows the way.
    const start = isApart
      ? Math.sign(last - rank) * 60
      : last > before.length
        ? tops.at(-1) - tops[index] + 60
        : distance;
    if (!start) return;
    item.animate([{ transform: `translateY(${start}px)` }, { transform: "none" }], {
      duration: 800,
      delay: 900,
      easing: "cubic-bezier(0.3, 1.2, 0.5, 1)",
      fill: "backwards",
    });
  });
}
