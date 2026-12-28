// Helpers shared by the student page and the big screen.

const root = document.querySelector("#game");
const status = document.querySelector("#connection");

const STATUS_TEXT = {
  connected: "Connecté",
  reconnecting: "Reconnexion…",
  stopped: "Déconnecté",
};

export function showStatus(name) {
  if (status.dataset.status === name) return;
  const isBack = name === "connected" && status.dataset.status === "reconnecting";
  status.dataset.status = name;
  status.classList.toggle("is-back", isBack);
  status.textContent = isBack ? "Connexion rétablie" : STATUS_TEXT[name];
}

// Show one screen and move the focus to its title, for keyboards and screen readers.
export function showScreen(name) {
  const target = root.querySelector(`[data-screen="${name}"]`);
  if (!target.hidden) return false;
  for (const screen of root.querySelectorAll("[data-screen]")) screen.hidden = screen !== target;
  target.querySelector("h1").focus({ preventScroll: true });
  scrollTo(0, 0);
  return true;
}

// Write the same text everywhere it appears. Always as text, never as HTML.
export function setField(name, text) {
  for (const element of root.querySelectorAll(`[data-field="${name}"]`)) {
    if (element.textContent !== String(text)) element.textContent = text;
    element.hidden = text === "";
  }
}

const GAP = /_{2,}/;

// The missing words « ___ » are drawn as a line. After the closing, `filling` completes the sentence.
export function setStatement(text, filling = "") {
  const parts = text.split(GAP);
  const isFilled = filling && parts.length === 2;
  for (const element of root.querySelectorAll('[data-field="statement"]')) {
    element.classList.toggle("is-long", text.length > 90);
    element.replaceChildren(
      ...parts.flatMap((part, index) => (index ? [createGap(isFilled ? filling : ""), part] : [part])),
    );
  }
}

function createGap(text) {
  if (text) return create("span", { text, className: "gap--filled" });
  return create("span", { className: "gap", role: "img", "aria-label": "mot manquant" });
}

export function showTopic(question) {
  setField("topic", question ? `${question.level} · ${question.topic}` : "");
}

// The first letter of a name in a coloured square. The name itself always stands beside it.
export const createTile = (name, colour) =>
  create("span", {
    className: "tile",
    "data-letter": [...name][0].toLocaleUpperCase("fr"),
    "data-colour": colour,
  });

export function create(tag, { text = "", className = "", ...attributes } = {}, children = []) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  element.append(...children);
  return element;
}

// The usual narrow space between thousands is missing in our font.
const write = (count) => count.toLocaleString("fr").replace(/\s/g, "\u00a0");
export const plural = (count, word) => `${write(count)} ${word}${count > 1 ? "s" : ""}`;
export const ordinal = (rank) => (rank === 1 ? "1re place" : `${rank}e place`);

export class Timer {
  // `onHurry` is called at each of the last five seconds, with the exact time left.
  constructor(now, onHurry = () => {}) {
    this.now = now;
    this.onHurry = onHurry;
  }

  start({ deadline, time_limit: limit }) {
    this.stop();
    document.body.classList.add("is-timed");
    const draw = () => {
      const left = Math.max(0, deadline - this.now());
      const seconds = Math.ceil(left / 1000);
      const part = Math.min(1, left / (limit * 1000));
      document.querySelector("#timer-bar").style.transform = `scaleX(${part})`;
      const isTense = seconds > 0 && seconds <= 5;
      document.body.classList.toggle("is-tense", isTense);
      if (isTense && seconds !== this.last) this.onHurry(left / 1000);
      this.last = seconds;
      for (const label of root.querySelectorAll("[data-timer-clock]")) label.textContent = seconds;
      const text = seconds > 0 ? plural(seconds, "seconde") : "Temps écoulé";
      for (const label of root.querySelectorAll("[data-timer-text]")) label.textContent = text;
    };
    draw();
    this.interval = setInterval(draw, 250);
  }

  stop() {
    clearInterval(this.interval);
    document.body.classList.remove("is-tense", "is-timed");
  }
}

// 3, 2, 1 before a question. The server sends the question itself when it is over.
export class Countdown {
  constructor(now, { onCount = () => {}, askAgain }) {
    this.now = now;
    this.onCount = onCount;
    this.askAgain = askAgain;
  }

  start(opensAt) {
    this.stop();
    let shown = 0;
    let nextRequest = opensAt + 700;
    const draw = () => {
      const left = opensAt - this.now();
      const count = Math.min(3, Math.ceil(left / 1000));
      if (count > 0 && count !== shown) {
        shown = count;
        document.querySelector("#countdown").replaceChildren(create("b", { text: count }));
        this.onCount(count);
      }
      if (this.now() > nextRequest) {
        // The message was lost on the way.
        nextRequest = this.now() + 1500;
        this.askAgain();
      }
    };
    draw();
    this.interval = setInterval(draw, 50);
  }

  stop() {
    clearInterval(this.interval);
  }
}

export const hasChoices = ({ type }) => type === "qcm" || type === "qcm_image";

export const drawPicture = ({ address, text }, className) =>
  create("img", { className, src: address, alt: text });

export function drawImage(container, image) {
  container.replaceChildren(...(image ? [drawPicture(image, "media__image")] : []));
}

// A choice is a text, or a picture for a `qcm_image` question.
export const drawChoice = (choice) =>
  typeof choice === "string" ? create("span", { text: choice }) : drawPicture(choice, "answer__picture");
