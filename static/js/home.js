// The home page: the sky of letters, the sample questions and the button that stops both.

import { isCalm } from "./live/effects.js";
import { Sky } from "./sky.js";

const THINK = 2600;
const READ = 2800;

const cards = [...document.querySelectorAll(".demo__card")];
const button = document.querySelector("#motion");
const sky = new Sky(document.querySelector("#sky"), ".welcome h1, .welcome .pin-form, .demo, #motion");

let shown = 0;
let timer = 0;

function show(index, isAnswered) {
  shown = index;
  cards.forEach((card, place) => {
    card.classList.toggle("is-shown", place === index);
    card.classList.toggle("is-answered", place === index && isAnswered);
  });
}

function play() {
  clearTimeout(timer);
  if (isCalm() || sky.isPaused || document.hidden) return;
  const isAnswered = cards[shown].classList.contains("is-answered");
  timer = setTimeout(
    () => {
      if (isAnswered) show((shown + 1) % cards.length, false);
      else show(shown, true);
      play();
    },
    isAnswered ? READ : THINK,
  );
}

button.addEventListener("click", () => {
  sky.pause(!sky.isPaused);
  button.textContent = sky.isPaused ? "Relancer les animations" : "Arrêter les animations";
  play();
});
document.addEventListener("visibilitychange", play);
if (!isCalm()) {
  button.hidden = false;
  play();
}

// Sections below the screen appear gently, once. Without this script they are simply there.
if (!isCalm() && "IntersectionObserver" in window) {
  const watcher = new IntersectionObserver((entries) => {
    for (const { target, isIntersecting } of entries) {
      if (!isIntersecting) continue;
      target.classList.remove("is-waiting");
      watcher.unobserve(target);
    }
  });
  for (const section of document.querySelectorAll("[data-appears]")) {
    if (section.getBoundingClientRect().top < innerHeight) continue;
    section.classList.add("is-waiting");
    watcher.observe(section);
  }
}
