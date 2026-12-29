// Shows only the options of the chosen mode. Without JavaScript, everything stays visible.

import { QuestionCount } from "./question-count.js";

const mode = document.querySelector("#id_mode");
const options = { equipes: "#id_team_count", evaluation: "#id_is_shuffled" };

function update() {
  for (const [name, selector] of Object.entries(options)) {
    // A member has fewer options than a teacher.
    const field = document.querySelector(selector)?.closest(".field");
    if (field) field.hidden = mode.value !== name;
  }
  for (const item of document.querySelectorAll("[data-mode]")) {
    item.hidden = item.dataset.mode !== mode.value;
  }
}

mode.addEventListener("change", update);
update();

const { memory } = window;
const count = new QuestionCount();
const whole = document.querySelector("#id_whole_quiz");
if (!document.querySelector(".form-errors, .errorlist")) count.start(memory.choice().count);

function choose() {
  count.isOff = whole.checked;
}
whole.addEventListener("change", choose);
window.addEventListener("pageshow", choose);
whole.form.addEventListener("submit", () => {
  if (!whole.checked) memory.rememberChoice({ count: count.value });
});
