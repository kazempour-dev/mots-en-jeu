// The page where a teacher listens to the sounds and chooses the music.
import { save, settings } from "./live/sound.js";

const players = document.querySelectorAll("audio");
for (const player of players) {
  player.addEventListener("play", () => {
    for (const other of players) if (other !== player) other.pause();
  });
}

for (const group of document.querySelectorAll("[data-kind]")) {
  const { kind } = group.dataset;
  for (const choice of group.querySelectorAll("input")) {
    choice.checked = choice.value === settings[kind];
    choice.addEventListener("change", () => save(kind, choice.value));
  }
}

const effect = new Audio();
for (const button of document.querySelectorAll("[data-effect]")) {
  button.addEventListener("click", () => {
    effect.src = button.dataset.effect;
    effect.play();
  });
}
