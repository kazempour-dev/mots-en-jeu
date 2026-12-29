// « Activer les animations » and « Arrêter les animations », wherever a page offers them.
import { isCalm } from "./live/effects.js";

const { memory } = window;

export function connectMotion(button, { onChange = () => {} } = {}) {
  // Beside a celebration, most people need no button: it appears when the movements are off.
  const isDiscreet = "discreet" in button.dataset;
  const draw = () => {
    button.textContent = isCalm() ? "Activer les animations" : "Arrêter les animations";
    button.hidden = isDiscreet && !isCalm() && !memory.motion();
  };
  button.addEventListener("click", () => {
    memory.switchMotion();
    onChange(!isCalm());
  });
  document.addEventListener("motionchange", draw);
  draw();
}
