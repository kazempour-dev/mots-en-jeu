import { connectAccents } from "../accents.js";
import { connectMotion } from "../motion.js";
import { WordOrder } from "../word-order.js";
import { Connection } from "./connection.js";
import { countUp, fly } from "./effects.js";
import { celebrate, celebrateOnce } from "./feast.js";
import { drawRanking, TeamHistory } from "./ranking.js";
import {
  Countdown,
  create,
  drawChoice,
  drawImage,
  hasChoices,
  ordinal,
  plural,
  setField,
  setStatement,
  showScreen,
  showStatus,
  showTopic,
  Timer,
} from "./screen.js";

const LETTERS = "ABCD";
const PRAISE = ["Bien joué !", "Exact !", "C'est juste !", "Très bien !"];
// When each place is complete on the big screen, plus a moment: the phone never comes first.
const REVEALS = { 1: 5000, 2: 3200, 3: 1600 };
const REVEAL_OTHERS = 5400;
const COMFORT = ["Pas cette fois.", "On continue !", "Ce n'est pas grave."];

const game = document.querySelector("#game").dataset.game;
const choices = document.querySelector("#choices");
const textForm = document.querySelector("#text-form");
const textInput = document.querySelector("#text-answer");
const orderForm = document.querySelector("#order-form");
const order = new WordOrder(orderForm);
const message = document.querySelector("#answer-message");
const root = document.querySelector("#game");
const reportForm = document.querySelector("#report-form");
const finished = document.querySelector('[data-screen="finished"]');
const feast = document.querySelector("#feast");

let state = null;
// The answer on its way: sent again after a reconnection, until the server confirms it.
let pending = null;
let drawnQuestion = 0;
const teamHistory = new TeamHistory();

const connection = new Connection(`/ws/jeu/${game}/`, {
  onStatus(status) {
    showStatus(status);
    if (status === "stopped") {
      timer.stop();
      showScreen("removed");
    }
  },
  onMessage(type, data) {
    if (type === "state") render(data);
    else if (type === "answer.accepted") confirmAnswer(data.question);
    else if (type === "error") showError(data);
  },
});
const timer = new Timer(() => connection.now());
const countdown = new Countdown(() => connection.now(), {
  askAgain: () => connection.send("state.request"),
});

const SCREENS = {
  LOBBY: renderLobby,
  QUESTION_OPEN: renderQuestion,
  QUESTION_CLOSED: renderResult,
  LEADERBOARD: renderLeaderboard,
  FINISHED: renderEnd,
};

function render(data) {
  // Somebody who opens the page in the middle must not wait for the effects.
  root.classList.toggle("is-resumed", !state || state.version === data.version);
  state = data;
  const { me } = data;
  countdown.stop();
  showTopic(data.question);
  // An assessment shows no points.
  const score = me.score === undefined ? "" : plural(me.score, "point");
  document.querySelector("#score").textContent = score;
  setField("score", me.score ? score : "");
  if (me.player_count) showPlace(me);
  setField("team-rank", me.team_rank ? `${me.team} : ${ordinal(me.team_rank)}` : "");
  setField("progress", `Question ${data.position} sur ${data.question_count}`);
  if (data.question) setStatement(data.question.statement);
  if (data.state !== "QUESTION_OPEN") {
    timer.stop();
    pending = null;
  }
  SCREENS[data.state]();
}

// During the game everybody reads « 7e place sur 18 ». At the end the server leaves out the rank of
// the lower half: they read their progress and the next place.
function showPlace(me) {
  const { rank, player_count: count, points_to_next: missing } = me;
  const next = missing ? `Encore ${plural(missing, "point")} pour gagner une place.` : "";
  setField("rank", rank ? `${ordinal(rank)} sur ${count}` : next);
  setField("next-place", next);
  const [large, ...rest] = rank
    ? [...ordinal(rank).split(" "), `sur ${count}`]
    : [me.right_count, me.right_count > 1 ? "bonnes réponses" : "bonne réponse", `sur ${me.played_count}`];
  for (const element of document.querySelectorAll("[data-rank-text]")) {
    element.replaceChildren(create("b", { text: large }), ` ${rest.join(" ")}`);
    // A large zero would help nobody.
    element.hidden = !rank && !me.right_count;
  }
}

function renderLobby() {
  showScreen("lobby");
}

function renderLeaderboard() {
  const { rank, previous_rank: before } = state.me;
  const won = before ? before - rank : 0;
  const places = `${plural(Math.abs(won), "place")}`;
  setField("move", won > 0 ? `▲ Tu gagnes ${places}` : won < 0 ? `▼ Tu perds ${places}` : "");
  document.querySelector("#move").dataset.way = won < 0 ? "down" : "up";
  if (showScreen("leaderboard")) renderStandings();
}

// The same table as on the big screen. A player who is not in it stands below, alone:
// the names of the lower half are for nobody else.
function renderStandings() {
  const { leaderboard, teams, me, position } = state;
  const canMove = position > 1 && !root.classList.contains("is-resumed");
  const list = document.querySelector("#standings");
  document.querySelector("#own-total").hidden = !teams || !me.score;
  if (teams) {
    const { rows, hasMoves } = teamHistory.add(teams);
    const marked = rows.map((team) => ({ ...team, isOwn: team.name === me.team }));
    drawRanking(list, marked, canMove && hasMoves);
    return;
  }
  const rows = leaderboard.map((row) => ({ ...row, isOwn: row.nickname === me.nickname }));
  if (!rows.some(({ isOwn }) => isOwn)) {
    const { colour } = document.querySelector(".live-header .tile").dataset;
    rows.push({ ...me, colour, isOwn: true, isApart: true });
  }
  drawRanking(list, rows, canMove);
}

function renderQuestion() {
  const { question, me } = state;
  if (!me.is_playing) {
    showScreen("late");
    return;
  }
  if (!question) {
    countdown.start(state.countdown.opens_at);
    showScreen("countdown");
    return;
  }
  timer.start(question);
  if (me.answer !== null) {
    showSent(me.answer);
    return;
  }
  if (drawnQuestion !== question.position) drawQuestion(question);
  showScreen("question");
  if (pending?.question === question.position) connection.send("answer.submit", pending);
}

function drawQuestion(question) {
  drawnQuestion = question.position;
  textForm.hidden = question.type !== "texte";
  orderForm.hidden = question.type !== "ordre";
  choices.hidden = !hasChoices(question);
  choices.classList.toggle("answers--pictures", question.type === "qcm_image");
  drawImage(document.querySelector("#media"), question.image);
  document.querySelector("#audio-note").hidden = !question.audio;
  textInput.value = "";
  message.textContent = "";
  if (question.type === "ordre") order.start(question.choices);
  choices.replaceChildren(
    ...(hasChoices(question) ? question.choices : []).map((choice, index) => {
      const letter = create("span", { text: LETTERS[index], className: "answer__letter" });
      const button = create("button", { type: "button", className: "answer" }, [
        letter,
        drawChoice(choice),
      ]);
      button.addEventListener("click", () => submit(index + 1));
      return button;
    }),
  );
  lockAnswers(false);
}

function submit(value) {
  if (pending) return;
  pending = { question: state.question.position, value };
  if (hasChoices(state.question)) choices.children[value - 1].classList.add("is-chosen");
  lockAnswers(true);
  message.textContent = "Envoi…";
  if (!connection.send("answer.submit", pending)) {
    message.textContent = "Pas de connexion. Ta réponse partira dès le retour du réseau.";
  }
}

function lockAnswers(isLocked) {
  for (const control of document.querySelectorAll("#choices button, #text-form :is(input, button)")) {
    control.disabled = isLocked;
  }
  if (!orderForm.hidden) {
    order.lock(isLocked);
    orderForm.querySelector(".button--large").disabled = isLocked;
  }
}

function confirmAnswer(position) {
  if (pending?.question !== position) return;
  state.me.answer = pending.value;
  pending = null;
  if (state.state === "QUESTION_OPEN") showSent(state.me.answer);
}

function showSent(answer) {
  const { question } = state;
  const isPicture = question.type === "qcm_image";
  setField("own-answer", isPicture ? LETTERS[answer - 1] : describeAnswer(question, answer));
  drawImage(document.querySelector("#own-picture"), isPicture ? question.choices[answer - 1] : null);
  showScreen("sent");
}

function describeAnswer({ type, choices: options }, answer) {
  if (type === "qcm") return options[answer - 1];
  if (type === "ordre") return answer.map((place) => options[place - 1]).join(" ");
  return answer;
}

function showError({ code, message: text }) {
  message.textContent = text;
  if (code === "already_answered") connection.send("state.request");
  if (code === "invalid_message" || code === "rate_limited") {
    pending = null;
    choices.querySelector(".is-chosen")?.classList.remove("is-chosen");
    lockAnswers(false);
  }
}

function renderResult() {
  const { me, solution, question } = state;
  if (state.mode === "evaluation") {
    showScreen(me.is_playing ? "saved" : "late");
    return;
  }
  if (!me.is_playing) {
    showScreen("late");
    return;
  }
  const { quality, points, understood, streak } = me.result;
  const pick = (texts) => texts[question.position % texts.length];
  const isSilent = me.answer === null;
  const [kind, icon, title, note] =
    quality === 1
      ? ["right", "✓", "Juste", pick(PRAISE)]
      : quality > 0
        ? ["almost", "≈", "Presque juste", "Attention aux accents"]
        : ["wrong", "✕", isSilent ? "Pas de réponse" : "Faux", pick(COMFORT)];
  document.querySelector("#verdict").dataset.kind = kind;
  setField("verdict-icon", icon);
  setField("verdict", title);
  setField("verdict-note", note);
  setField("solution", solution.text);
  const isPicture = question.type === "qcm_image";
  const picture = isPicture ? question.choices[solution.correct_choice - 1] : question.image;
  drawImage(document.querySelector("#solution-picture"), picture);
  setField("explanation", solution.explanation);
  showUnderstood(understood);
  setField("streak", `${streak} bonnes réponses de suite`);
  document.querySelector("#streak").hidden = streak < 2;
  document.querySelector("#report").hidden = !solution.can_report;
  if (showScreen("result")) {
    const isResumed = root.classList.contains("is-resumed");
    countUp(document.querySelector('[data-field="points"]'), {
      from: isResumed ? points : 0,
      to: points,
      delay: 1200,
      write: (value) => `+ ${plural(value, "point")}`,
    });
    document.querySelector("#report").open = false;
    document.querySelector("#report-message").textContent = "";
    reportForm.reset();
    reportForm.hidden = false;
  }
}

function showUnderstood(understood) {
  for (const button of document.querySelectorAll("[data-understood]")) {
    button.setAttribute("aria-pressed", String(button.dataset.understood === String(understood)));
  }
}

function renderEnd() {
  const { review, nickname, celebration } = state.me;
  const isAssessment = state.mode === "evaluation";
  if (isAssessment) {
    setField("result-count", `${plural(review.right_count, "bonne réponse")} sur ${review.played_count}`);
  }
  const award = state.awards?.find(({ winners }) => winners.some((one) => one.nickname === nickname));
  setField("award", award ? `Prix « ${award.title} »` : "");
  document.querySelector("#award").hidden = !award;
  setField("fact", review.fact);
  fillFeast(celebration);
  renderTopics(review.topics);
  renderReview(review.questions ?? []);
  if (!showScreen("finished")) return;
  // Measured from the end of the game: a phone that comes back later does not wait again.
  const delay = REVEALS[celebration.place] ?? REVEAL_OTHERS;
  const left = isAssessment ? 0 : state.ended_at + delay - connection.now();
  if (left > 0) {
    finished.classList.add("is-waiting");
    setTimeout(reveal, left);
  } else celebrateOnce(feast, game);
}

function reveal() {
  finished.classList.remove("is-waiting");
  finished.querySelector("h1").focus({ preventScroll: true });
  celebrateOnce(feast, game);
}

function fillFeast({ group, place, title: words, sentence, next }) {
  const { team, score } = state.me;
  feast.dataset.group = group;
  feast.dataset.rank = place ?? "";
  if (team) feast.dataset.team = "";
  feast.querySelector("[data-place]").textContent = place ?? "";
  const isWinner = group === "winner";
  const title = isWinner ? `${team ? `${team} : ` : ""}${ordinal(place)}` : words;
  setField("feast-title", title);
  setField("feast-score", isWinner ? `${state.me.nickname} · ${plural(score, "point")}` : "");
  setField("feast-sentence", sentence);
  setField("feast-next", next);
}

// Topics to work on. A topic without a question in free practice has no button.
function renderTopics(topics) {
  const { practice } = document.querySelector("#topics").dataset;
  document.querySelector("#topics-box").hidden = topics.length === 0;
  document.querySelector("#topics").replaceChildren(
    ...topics.map(({ level, name, id }) => {
      const label = `${name} (${level})`;
      if (!id || !practice) return create("li", { text: label });
      const address = `${practice}?niveau=${level}&theme=${id}`;
      return create("li", {}, [
        create("a", { className: "button", href: address, text: `S'entraîner : ${label}` }),
      ]);
    }),
  );
}

// After an assessment: every question, with the answers that were held back.
function renderReview(questions) {
  document.querySelector("#review-box").hidden = questions.length === 0;
  document.querySelector("#review").replaceChildren(
    ...questions.map(({ statement, quality, answer, solution, explanation }) => {
      const verdict = quality === 1 ? "✓ Juste" : quality > 0 ? "≈ Presque juste" : "✕ Faux";
      const line = (label, text) => create("p", {}, [`${label} : `, create("strong", { text })]);
      return create("li", {}, [
        create("p", { className: "review__statement", text: statement }),
        create("p", { text: answer ? verdict : "✕ Pas de réponse" }),
        ...(answer ? [line("Ta réponse", answer)] : []),
        ...(quality === 1 ? [] : [line("Bonne réponse", solution)]),
        ...(explanation ? [create("p", { text: explanation })] : []),
      ]);
    }),
  );
}

textForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const value = textInput.value.trim();
  if (value) submit(value);
  else message.textContent = "Écris d'abord ta réponse.";
});

orderForm.addEventListener("submit", (event) => {
  event.preventDefault();
  if (order.isComplete) submit([...order.places]);
  else message.textContent = "Place tous les mots avant d'envoyer.";
});

connectAccents(textInput);
connectMotion(feast.querySelector("[data-motion-button]"), {
  onChange: (isMoving) => isMoving && celebrate(feast),
});

const reactions = document.querySelectorAll("[data-reaction]");
for (const button of reactions) {
  button.addEventListener("click", () => {
    if (button.getAttribute("aria-disabled") === "true") return;
    if (!connection.send("reaction.send", { reaction: button.dataset.reaction })) return;
    fly(button.querySelector("img").cloneNode());
    // The server accepts one reaction a second.
    for (const item of reactions) item.setAttribute("aria-disabled", "true");
    setTimeout(() => {
      for (const item of reactions) item.removeAttribute("aria-disabled");
    }, 1100);
  });
}

for (const button of document.querySelectorAll("[data-understood]")) {
  button.addEventListener("click", () => {
    const understood = button.dataset.understood === "true";
    if (connection.send("feedback.submit", { question: state.position, understood })) {
      showUnderstood(understood);
    }
  });
}

reportForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const output = document.querySelector("#report-message");
  const body = new FormData(reportForm);
  body.set("question", state.position);
  try {
    const response = await fetch(reportForm.action, { method: "POST", body });
    output.textContent = (await response.json()).message;
    reportForm.hidden = response.ok;
  } catch {
    output.textContent = "Le signalement n'est pas parti. Réessaie.";
  }
});
