import { connectAccents } from "../accents.js";
import { WordOrder } from "../word-order.js";
import { Connection } from "./connection.js";
import { countUp, fly, throwConfetti } from "./effects.js";
import {
  Countdown,
  create,
  drawChoice,
  drawImage,
  hasChoices,
  ordinal,
  plural,
  setField,
  setMood,
  setTheme,
  showScreen,
  showStatus,
  Timer,
} from "./screen.js";

const LETTERS = "ABCD";
const PRAISE = ["Bien joué !", "Exact !", "C'est juste !", "Très bien !"];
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

let state = null;
// The answer on its way: sent again after a reconnection, until the server confirms it.
let pending = null;
let drawnQuestion = 0;
// Rank on the last leaderboard, to say how many places were won.
let lastRank = null;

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
  setTheme(data.question?.theme ?? data.countdown?.theme);
  document.querySelector("#score").textContent = plural(me.score, "point");
  setField("score", plural(me.score, "point"));
  setField("rank", me.rank ? `${ordinal(me.rank)} sur ${me.player_count}` : "");
  setField("team-rank", me.team_rank ? `${me.team} : ${ordinal(me.team_rank)}` : "");
  setField("progress", `Question ${data.position} sur ${data.question_count}`);
  if (data.question) setField("statement", data.question.statement);
  if (data.state !== "QUESTION_OPEN") {
    timer.stop();
    pending = null;
  }
  SCREENS[data.state]();
}

function renderLobby() {
  for (const button of document.querySelectorAll("[data-avatar]")) {
    const isOwn = button.dataset.avatar === state.me.avatar;
    button.setAttribute("aria-pressed", String(isOwn));
    if (isOwn) showAvatar(button.querySelector("img").src);
  }
  setMood("waiting");
  showScreen("lobby");
}

function showAvatar(address) {
  for (const id of ["#own-avatar", "#big-avatar"]) document.querySelector(id).src = address;
}

function renderLeaderboard() {
  const { rank } = state.me;
  const won = lastRank ? lastRank - rank : 0;
  const places = `${plural(Math.abs(won), "place")}`;
  setField("move", won > 0 ? `▲ Tu gagnes ${places}` : won < 0 ? `▼ Tu perds ${places}` : "");
  lastRank = rank;
  setMood(won < 0 ? "thinking" : "happy");
  showScreen("leaderboard");
}

function renderQuestion() {
  const { question, me } = state;
  setMood("thinking");
  if (!me.is_playing) {
    showScreen("late");
    return;
  }
  if (!question) {
    setMood("waiting");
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
  setMood("waiting");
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
        : ["wrong", "✗", isSilent ? "Pas de réponse" : "Faux", pick(COMFORT)];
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
  setMood({ right: streak > 2 ? "celebrating" : "happy", almost: "thinking", wrong: "sad" }[kind]);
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
  const { rank } = state.me;
  setField("farewell", rank <= 3 ? "Tu es sur le podium, bravo !" : "Merci d'avoir joué !");
  setMood(rank <= 3 ? "celebrating" : "happy");
  const isNew = showScreen("finished");
  if (isNew && rank <= 3 && !root.classList.contains("is-resumed")) throwConfetti(24, 5200);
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

for (const button of document.querySelectorAll("[data-avatar]")) {
  button.addEventListener("click", () =>
    connection.send("avatar.choose", { avatar: button.dataset.avatar }),
  );
}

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
