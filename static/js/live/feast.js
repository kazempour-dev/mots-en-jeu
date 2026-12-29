// The card at the end of a game or of a practice, with its short celebration.
// The card itself is ordinary content: it stays, and nothing on the page waits for the effects.
import { isCalm, throwConfetti } from "./effects.js";

const { memory } = window;
const LENGTH = { winner: 9000, good: 5500, warm: 3500 };
// [pieces, delay] of each wave.
const WAVES = {
  winner: [[36, 0], [28, 1700], [28, 3400], [24, 5000]],
  good: [[26, 200], [20, 1700]],
  warm: [],
};

let stop = () => {};

const isVisible = () =>
  new Promise((resolve) => {
    if (!document.hidden) resolve();
    else {
      const check = () => {
        if (document.hidden) return;
        document.removeEventListener("visibilitychange", check);
        resolve();
      };
      document.addEventListener("visibilitychange", check);
    }
  });

export function celebrate(card) {
  stop();
  if (isCalm()) return;
  const { group } = card.dataset;
  // Taken away for a moment, so that the movements start again after « Activer les animations ».
  card.classList.remove("is-playing");
  void card.offsetWidth;
  card.classList.add("is-playing");
  const waves = WAVES[group].map(([count, delay]) => throwConfetti(count, delay));
  const timer = setTimeout(() => stop(), LENGTH[group]);
  stop = () => {
    clearTimeout(timer);
    for (const wave of waves) wave?.remove();
    card.classList.remove("is-playing");
    document.removeEventListener("pointerdown", stop);
    document.removeEventListener("keydown", stop);
    stop = () => {};
  };
  // A touch anywhere ends the effects, and still presses what is under the finger.
  document.addEventListener("pointerdown", stop);
  document.addEventListener("keydown", stop);
}

// Once for each game: not again after a refresh, but later if the phone was locked at the end.
export async function celebrateOnce(card, id) {
  if (memory.isCelebrated(id)) return;
  await isVisible();
  if (memory.isCelebrated(id)) return;
  memory.setCelebrated(id);
  celebrate(card);
}
