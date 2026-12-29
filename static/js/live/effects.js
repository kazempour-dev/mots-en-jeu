// Small effects of the show. They never delay an answer and never change a score.

// One rule for scripts and style sheets, see memory.js.
export const isCalm = () => document.documentElement.dataset.motion === "calm";

// The final value is written at once for people who prefer no movement.
export function countUp(element, { from = 0, to, delay = 0, write }) {
  const start = performance.now() + delay;
  element.counting = start;
  const draw = (now) => {
    if (element.counting !== start) return;
    const part = isCalm() ? 1 : Math.min(1, Math.max(0, (now - start) / 900));
    element.textContent = write(Math.round(from + (to - from) * (1 - (1 - part) ** 3)));
    if (part < 1) requestAnimationFrame(draw);
  };
  draw(performance.now());
}

export function throwConfetti(count, delay) {
  if (isCalm()) return null;
  const box = document.createElement("div");
  box.className = "confetti";
  box.setAttribute("aria-hidden", "true");
  for (let n = 0; n < Math.min(count, 40); n += 1) {
    const piece = document.createElement("i");
    piece.style.left = `${Math.random() * 100}%`;
    piece.style.setProperty("--x", `${Math.random() * 120 - 60}px`);
    piece.style.setProperty("--r", `${400 + Math.random() * 700}deg`);
    piece.style.setProperty("--t", `${2600 + Math.random() * 1800}ms`);
    piece.style.setProperty("--d", `${delay + Math.random() * 1200}ms`);
    box.append(piece);
  }
  document.body.append(box);
  setTimeout(() => box.remove(), delay + 6000);
  return box;
}

const MAX_FLYING = 14;

export function fly(image) {
  const sky = document.querySelector("#flying");
  if (isCalm() || sky.querySelectorAll("img").length >= MAX_FLYING) return;
  image.style.left = `${5 + Math.random() * 82}%`;
  image.addEventListener("animationend", () => image.remove());
  sky.append(image);
}
