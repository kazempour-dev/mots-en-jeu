import { connectMotion } from "../motion.js";
import { Sky } from "../sky.js";
import { Connection } from "./connection.js";
import { countUp, fly, isCalm, throwConfetti } from "./effects.js";
import {
  Countdown,
  create,
  createTile,
  drawChoice,
  drawImage,
  drawPicture,
  hasChoices,
  plural,
  setField,
  setStatement,
  showScreen,
  showStatus,
  showTopic,
  Timer,
} from "./screen.js";
import {
  addTension,
  listenForPermission,
  prepareEffects,
  save,
  setVolume,
  settings,
  sounds,
  startMusic,
  stopMusic,
  toggleMute,
} from "./sound.js";

const LETTERS = "ABCD";
// Third, second, then first: the same times as in live.css.
const PODIUM_DELAYS = [4200, 2400, 800];
const AWARDS_DELAY = 6200;
const GOAL_DELAY = 8600;
// Beyond this number, equal winners become « et 4 autres ».
const MAX_WINNERS = 3;
// Labels of the distribution, for questions without choices.
const RESULTS = { texte: ["Juste", "Accents à revoir", "Faux"], ordre: ["Juste", "Faux"] };
const HINTS = {
  qcm: "",
  qcm_image: "",
  texte: "Écris ta réponse sur ton téléphone.",
  ordre: "Remets les mots dans l'ordre sur ton téléphone.",
};

const root = document.querySelector("#game");
const game = root.dataset.game;
const message = document.querySelector("#host-message");
const players = document.querySelector("#players");
const lock = document.querySelector("#lock");
const start = document.querySelector('[data-command="game.start"]');
const dialog = document.querySelector("#confirm");

// Letters in the sky of the lobby and of the podium, never during a question.
const SKY_WORDS = { LOBBY: "jouer mots prêt français", FINISHED: "bravo super merci mots" };
const sky = new Sky(
  document.querySelector("#sky"),
  ".live-header > *, .lobby > *, .host-actions > *, #lobby-empty, #players, #sound-hint, .finale h1, .finale .mascot, .place, .award, .goal, .finale .toolbar, .finale .ranking",
  { isWanted: false },
);
const audio = document.querySelector("#audio");
// Only in a game that goes on by itself.
const auto = document.querySelector("#auto");
const pause = document.querySelector("#pause");

let state = null;
let drawnMedia = 0;
let nextAt = null;
let isPaused = false;
// Moves the teacher has not waited for must not make a sound on the next screen.
let planned = [];
// Rows of the last leaderboard of the teams, to show who moved.
let lastTeams = new Map();

const connection = new Connection(`/ws/pilotage/${game}/`, {
  onStatus(status) {
    showStatus(status);
    if (status === "stopped") {
      timer.stop();
      showScreen("closed");
      sky.show(false);
    }
  },
  onMessage(type, data) {
    if (type === "state") render(data);
    else if (type === "host") renderInfo(data);
    else if (type === "reaction") showReaction(data.reaction);
    else if (type === "error") message.textContent = data.message;
  },
});
const timer = new Timer(
  () => connection.now(),
  // An audio question needs silence.
  (left) => isQuiet(state) || addTension(left),
);
const countdown = new Countdown(() => connection.now(), {
  onCount: () => sounds.count(),
  askAgain: () => connection.send("state.request"),
});

// During an assessment nothing distracts.
const isAssessment = ({ mode }) => mode === "evaluation";
const isQuiet = (data) => isAssessment(data) || Boolean(data.question?.audio);

// An assessment has its own screens after a question and at the end.
function screenOf(data) {
  if (data.countdown) return "countdown";
  const own = { QUESTION_CLOSED: "ANSWERS_SAVED", FINISHED: "ASSESSMENT_OVER" };
  return (isAssessment(data) && own[data.state]) || data.state;
}

function render(data) {
  const isNew = state?.version !== data.version;
  const isResumed = !state || !isNew;
  if (isNew) root.classList.toggle("is-resumed", isResumed);
  state = data;
  document.body.dataset.state = data.state;
  showTopic(data.question);
  countdown.stop();
  if (isNew) message.textContent = "";
  setField("progress", `Question ${data.position} sur ${data.question_count}`);
  document.querySelector("#end").hidden = data.state === "FINISHED";
  document.querySelector("#header-pin").hidden = ["LOBBY", "FINISHED"].includes(data.state);
  if (data.question) setStatement(data.question.statement, findFilling(data));
  if (data.state === "QUESTION_OPEN" && data.question) renderQuestion(data.question);
  else timer.stop();
  if (data.solution) renderSolution(data);
  renderMedia(data.question);
  const end = isAssessment(data) ? "Terminer l'évaluation" : "Voir le podium";
  setField("next-label", data.position < data.question_count ? "Question suivante" : end);
  if (data.countdown) countdown.start(data.countdown.opens_at);
  const screen = screenOf(data);
  const isShown = showScreen(screen);
  sky.show(screen in SKY_WORDS, SKY_WORDS[screen]);
  if (data.leaderboard && isShown) renderRankings(data, isResumed);
  if (data.goal && isShown) renderGoal(data);
  if (data.awards) renderAwards(data.awards);
  if (data.state === "LOBBY" && !isQuiet(data)) startMusic("attente");
  else if (data.state === "QUESTION_OPEN" && data.question && !isQuiet(data)) startMusic("question");
  else stopMusic();
  if (isShown) announce(data, isResumed);
}

// The word that completes the sentence, once the question is closed.
function findFilling({ question, solution }) {
  if (!solution || question.type === "qcm_image" || question.type === "ordre") return "";
  return question.type === "texte" ? solution.text.split(" ou ")[0] : solution.text;
}

// The sounds and the confetti of each new screen.
function announce(data, isResumed) {
  const { state: name, question, solution, goal, awards } = data;
  planned.forEach(clearTimeout);
  planned = [];
  if (isResumed || isAssessment(data)) return;
  const plan = (action, delay) => planned.push(setTimeout(action, delay));
  if (name === "QUESTION_OPEN") {
    if (question && !question.audio) sounds.go();
  } else if (name === "QUESTION_CLOSED") {
    const answers = solution.distribution.reduce((sum, count) => sum + count, 0);
    const right = solution.distribution[hasChoices(question) ? solution.correct_choice - 1 : 0];
    const isGood = answers > 0 && right * 2 >= answers;
    sounds.suspense();
    plan(sounds[isGood ? "right" : "wrong"], 1250);
    if (solution.streak_count) plan(sounds.streak, 2500);
  } else if (name === "LEADERBOARD") {
    plan(sounds.move, 900);
  } else if (name === "FINISHED") {
    const places = document.querySelector("#podium").children.length;
    PODIUM_DELAYS.slice(0, places).forEach((delay, place) => plan(() => sounds.step(place), delay));
    if (places) {
      plan(sounds.fanfare, PODIUM_DELAYS[0] + 350);
      for (const wave of [200, 2300, 4400]) throwConfetti(40, PODIUM_DELAYS[0] + wave);
    }
    if (awards.length) plan(sounds.streak, AWARDS_DELAY);
    if (goal.is_reached && places) {
      plan(sounds.goal, GOAL_DELAY + 700);
      throwConfetti(40, GOAL_DELAY + 700);
    }
  }
}

function showReaction(name) {
  fly(document.querySelector(`#flying [data-reaction="${name}"]`).content.cloneNode(true).firstChild);
}

function renderQuestion(question) {
  timer.start(question);
  const list = document.querySelector("#open-choices");
  list.classList.toggle("host-choices--pictures", question.type === "qcm_image");
  list.replaceChildren(
    ...(hasChoices(question) ? question.choices : []).map((choice, index) =>
      create("li", {}, [
        create("span", { text: LETTERS[index], className: "answer__letter" }),
        drawChoice(choice),
      ]),
    ),
  );
  const words = question.type === "ordre" ? question.choices : [];
  document.querySelector("#open-words").replaceChildren(
    ...words.map((text) => create("li", { text })),
  );
  setField("hint", HINTS[question.type]);
}

function renderSolution({ question, solution }) {
  // With choices, the right row says it already.
  const line = document.querySelector("#host-solution");
  line.classList.toggle("visually-hidden", hasChoices(question));
  setField("solution", solution.text);
  setField("explanation", solution.explanation);
  const count = solution.streak_count;
  setField("streaks", count ? `${plural(count, "joueur")} en série : au moins 3 bonnes réponses de suite` : "");
  document.querySelector("#streaks").hidden = !count;
  const isChoice = hasChoices(question);
  const isPicture = question.type === "qcm_image";
  const labels =
    RESULTS[question.type] ??
    question.choices.map((choice, i) => (isPicture ? "" : choice));
  const correct = isChoice ? solution.correct_choice - 1 : 0;
  const most = Math.max(1, ...solution.distribution);
  const bars = document.querySelector("#bars");
  if (bars.dataset.version === String(state.version)) return;
  bars.dataset.version = state.version;
  bars.classList.toggle("bars--plain", !isChoice);
  bars.replaceChildren(
    ...labels.map((label, index) => {
      const count = solution.distribution[index];
      const bar = create("span", { className: "bar__fill" });
      const width = `scaleX(${count / most})`;
      bar.style.transform = width;
      if (!isCalm() && !root.classList.contains("is-resumed")) {
        bar.animate([{ transform: "scaleX(0)" }, { transform: width }], {
          duration: 700,
          delay: 1350,
          easing: "cubic-bezier(0.2, 0.8, 0.2, 1)",
          fill: "backwards",
        });
      }
      const isCorrect = index === correct;
      const letter = isChoice
        ? [create("span", { text: LETTERS[index], className: "answer__letter" })]
        : [];
      const picture = isPicture ? [drawPicture(question.choices[index], "bar__picture")] : [];
      const tick = isCorrect ? [create("span", { text: "✓", className: "bar__tick" })] : [];
      return create("li", { className: isCorrect ? "bar bar--correct" : "bar" }, [
        ...letter,
        create("span", { className: "bar__label" }, [
          ...(label ? [create("span", { text: label })] : []),
          ...picture,
          ...tick,
        ]),
        create("span", { className: "bar__track" }, [bar]),
        create("strong", { text: count }),
      ]);
    }),
  );
}

function renderRankings({ state: name, leaderboard, teams, position }, isResumed) {
  for (const title of document.querySelectorAll("[data-teams-only]")) title.hidden = !teams;
  // Before the first question nobody had a place, so there is no move to show.
  const canMove = !isResumed && position > 1;
  if (name === "FINISHED") {
    document.querySelector(".finale").classList.toggle("finale--teams", Boolean(teams));
    renderPodium((teams ?? leaderboard).slice(0, 3));
    fillRanking("players", teams ? leaderboard : [], false);
    return;
  }
  // Between two questions, only the teams matter in a team game.
  fillRanking("players", teams ? [] : leaderboard, canMove);
  const rows = (teams ?? []).map((team) => {
    const last = lastTeams.get(team.name);
    return { ...team, previous_rank: last?.rank, previous_score: last?.score };
  });
  fillRanking("teams", rows, canMove && lastTeams.size > 0);
  lastTeams = new Map(rows.map((team) => [team.name, team]));
}

function renderPodium(rows) {
  document.querySelector("#podium").replaceChildren(
    ...rows.map(({ rank, nickname, name, colour, score }) =>
      create("li", { className: "place", "data-rank": rank }, [
        create("div", { className: "hero" }, [
          ...(nickname ? [createTile(nickname, colour)] : []),
          create("strong", { text: nickname ?? name }),
          create("span", { text: plural(score, "point") }),
        ]),
        create("span", { className: "step", text: rank }),
      ]),
    ),
  );
}

// The goal belongs to the whole class: it does not depend on the ranking.
function renderGoal({ goal: { percent, target, is_reached: isReached } }) {
  const text = isReached
    ? `Objectif de la classe atteint : ${percent} % de réussite !`
    : `Réussite de la classe : ${percent} %. Objectif : ${target} %.`;
  setField("goal", text);
  for (const box of document.querySelectorAll(".goal")) {
    box.classList.toggle("is-reached", isReached);
    box.querySelector(".goal__fill").style.transform = `scaleX(${percent / 100})`;
    box.querySelector(".goal__target").style.left = `${target}%`;
  }
}

function renderAwards(awards) {
  const list = document.querySelector("#awards");
  list.hidden = awards.length === 0;
  list.replaceChildren(
    ...awards.map(({ title, reason, winners }, index) => {
      const others = winners.length - MAX_WINNERS;
      const card = create("li", { className: "award" }, [
        create("h2", { text: title }),
        ...winners.slice(0, MAX_WINNERS).map(({ nickname, colour }) =>
          create("p", { className: "award__winner" }, [
            createTile(nickname, colour),
            create("strong", { text: nickname }),
          ]),
        ),
        ...(others > 0 ? [create("p", { text: `et ${plural(others, "autre")}` })] : []),
        create("p", { className: "award__reason", text: reason }),
      ]);
      card.style.setProperty("--at", `${AWARDS_DELAY + index * 500}ms`);
      return card;
    }),
  );
}

function fillRanking(kind, rows, canMove) {
  for (const list of document.querySelectorAll(`[data-ranking="${kind}"]`)) {
    list.hidden = rows.length === 0;
    list.replaceChildren(...rows.map((row) => createRow(row, canMove)));
    if (canMove && !isCalm()) moveRows([...list.children], rows);
  }
}

function createRow(row, canMove) {
  const { rank, nickname, name, colour, score } = row;
  const points = create("strong", { className: "ranking__score", text: plural(score, "point") });
  if (canMove) {
    const write = (value) => plural(value, "point");
    countUp(points, { from: row.previous_score, to: score, delay: 300, write });
  }
  const won = canMove ? row.previous_rank - rank : 0;
  return create("li", { "data-rank": rank }, [
    create("span", { text: rank, className: "ranking__rank" }),
    ...(nickname ? [createTile(nickname, colour)] : []),
    create("span", { text: nickname ?? name, className: "ranking__name" }),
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
  const before = [...rows].sort((a, b) => a.previous_rank - b.previous_rank);
  const tops = items.map((item) => item.offsetTop);
  items.forEach((item, index) => {
    const distance = tops[before.indexOf(rows[index])] - tops[index];
    // Newcomers in the first five arrive from below.
    const start = rows[index].previous_rank > rows.length ? tops.at(-1) - tops[index] + 60 : distance;
    if (!start) return;
    item.animate([{ transform: `translateY(${start}px)` }, { transform: "none" }], {
      duration: 800,
      delay: 900,
      easing: "cubic-bezier(0.3, 1.2, 0.5, 1)",
      fill: "backwards",
    });
  });
}

// The image and the audio stay on the screen until the leaderboard.
function renderMedia(question) {
  const position = question?.position ?? 0;
  if (position === drawnMedia) return;
  drawnMedia = position;
  const hasMedia = Boolean(question?.image || question?.audio);
  document.querySelector("#media").hidden = !hasMedia;
  document.querySelector("#game").classList.toggle("has-media", hasMedia);
  drawImage(document.querySelector("#image"), question?.image);
  audio.pause();
  audio.hidden = !question?.audio;
  if (question?.audio) {
    audio.src = question.audio;
    // The browser may refuse to start by itself. The teacher then presses play.
    audio.play().catch(() => {});
  }
}

// The server moves the game on. This text only says when.
function showAuto() {
  if (!auto || !state) return;
  auto.hidden = !["QUESTION_OPEN", "QUESTION_CLOSED", "LEADERBOARD"].includes(state.state);
  const left = nextAt ? Math.max(0, Math.ceil((nextAt - connection.now()) / 1000)) : 0;
  const text = isPaused ? "En pause" : left ? `Suite dans ${left} s` : "";
  const label = document.querySelector("#auto-text");
  if (label.textContent !== text) label.textContent = text;
}

function renderInfo(info) {
  nextAt = info.next_at;
  isPaused = info.is_paused;
  if (pause) pause.textContent = isPaused ? "Reprendre" : "Pause";
  showAuto();
  setField("player-count", info.player_count);
  setField("player-word", info.player_count > 1 ? "joueurs" : "joueur");
  start.disabled = info.player_count === 0;
  lock.setAttribute("aria-pressed", String(info.entry_locked));
  lock.textContent = info.entry_locked ? "Entrée fermée – ouvrir" : "Fermer l'entrée";
  if (info.players) renderPlayers(info.players);
  setField("answered", info.answered_count ?? 0);
  setField("expected", info.expected_count ?? 0);
  setField("understood", info.understood_count ?? 0);
  setField("to-review", info.to_review_count ?? 0);
}

function renderPlayers(list) {
  document.querySelector("#lobby-empty").hidden = list.length > 0;
  players.classList.toggle("players--many", list.length > 30);
  const known = new Map([...players.children].map((item) => [item.dataset.player, item]));
  // Keep existing elements, so that only newcomers are animated.
  players.replaceChildren(
    ...list.map(({ id, nickname, colour, team_position: team }) => {
      if (known.has(String(id))) return known.get(String(id));
      const button = create("button", {
        type: "button",
        "aria-label": `${nickname}${team ? ` Équipe ${team}` : ""} – retirer de la partie`,
      });
      button.append(createTile(nickname, colour), create("span", { text: nickname, className: "players__name" }));
      // The space keeps both words apart for screen readers.
      if (team) button.append(" ", create("small", { text: `Équipe ${team}` }));
      button.addEventListener("click", () => removePlayer(id, nickname));
      return create("li", { "data-player": id }, [button]);
    }),
  );
}

async function removePlayer(id, nickname) {
  if (await confirm(`Retirer « ${nickname} » de la partie ?`, "Retirer")) {
    connection.send("player.remove", { player: id });
  }
}

function confirm(text, action) {
  document.querySelector("#confirm-text").textContent = text;
  document.querySelector("#confirm-yes").textContent = action;
  dialog.returnValue = "no";
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "yes"), { once: true });
  });
}

function command(type) {
  const isSent = connection.send(type, { state_version: state.version });
  if (!isSent) message.textContent = "Pas de connexion. Attendez le retour du réseau.";
}

for (const button of document.querySelectorAll("[data-command]")) {
  button.addEventListener("click", () => command(button.dataset.command));
}

if (auto) {
  pause.addEventListener("click", () => {
    const isSent = connection.send("game.pause", { paused: !isPaused });
    if (!isSent) message.textContent = "Pas de connexion. Attendez le retour du réseau.";
  });
  setInterval(showAuto, 250);
}

lock.addEventListener("click", () => {
  connection.send("entry.lock", { locked: lock.getAttribute("aria-pressed") !== "true" });
});

document.querySelector("#end").addEventListener("click", async () => {
  if (await confirm("Terminer la partie maintenant et afficher le podium ?", "Terminer")) {
    command("game.end");
  }
});

document.querySelector("#enlarge").addEventListener("click", () => {
  document.querySelector("#qr-dialog").showModal();
});
document.querySelector("#copy-link").addEventListener("click", async ({ currentTarget: button }) => {
  try {
    await navigator.clipboard.writeText(button.dataset.link);
    button.textContent = "Lien copié";
  } catch {
    message.textContent = `Le lien à copier : ${button.dataset.link}`;
  }
});

connectMotion(document.querySelector("#motion"));

const mute = document.querySelector("#mute");

function showMute() {
  mute.setAttribute("aria-pressed", String(settings.isMuted));
  mute.textContent = settings.isMuted ? "Remettre le son" : "Couper le son";
}

showMute();
mute.addEventListener("click", () => {
  toggleMute();
  showMute();
});
for (const kind of ["music", "effects"]) {
  const slider = document.querySelector(`#volume-${kind}`);
  slider.value = settings[kind];
  slider.addEventListener("input", () => setVolume(kind, slider.valueAsNumber));
}
for (const kind of ["attente", "question"]) {
  const choice = document.querySelector(`#track-${kind}`);
  choice.value = settings[kind];
  choice.addEventListener("change", () => {
    settings[kind] = choice.value;
    save(kind, choice.value);
    const isPlaying = state && !isQuiet(state) && (kind === "attente") === (state.state === "LOBBY");
    if (isPlaying && (kind === "attente" || state.question)) startMusic(kind);
  });
}
listenForPermission((isAllowed) => {
  document.querySelector("#sound-hint").hidden = isAllowed;
});
prepareEffects();
