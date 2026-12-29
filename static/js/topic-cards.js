// On the cards of a new quiz: hide the topics that have nothing at the chosen levels, and keep
// « Tous les thèmes » and the other topics apart. Without this script, the server checks the same.
import { QuestionCount } from "./question-count.js";

const form = document.querySelector("[data-topic-cards]");
const { memory } = window;
const levels = [...form.querySelectorAll('[name="levels"]')];
const topics = [...form.querySelectorAll('[name="topics"]')];
const count = new QuestionCount();
const all = form.querySelector('[name="all_topics"]');

function refresh() {
  const chosen = levels.filter((box) => box.checked).map((box) => box.value);
  for (const box of topics) {
    const place = box.closest("[data-levels]");
    const offered = place.dataset.levels.split(" ");
    place.hidden = chosen.length > 0 && !chosen.some((level) => offered.includes(level));
    if (place.hidden) box.checked = false;
  }
  for (const group of form.querySelectorAll("[data-group]")) {
    group.hidden = !group.querySelector("[data-levels]:not([hidden])");
  }
  all.checked = !topics.some((box) => box.checked);
  count.setAvailable(countQuestions(chosen));
}

// The questions of the chosen topics, or of all of them, at the chosen levels.
function countQuestions(chosen) {
  let sum = 0;
  for (const box of topics) {
    if (!all.checked && !box.checked) continue;
    for (const part of box.closest("[data-counts]").dataset.counts.split(" ")) {
      const [level, number] = part.split(":");
      if (!chosen.length || chosen.includes(level)) sum += Number(number);
    }
  }
  return sum;
}

if (!form.querySelector(".form-errors, .errorlist")) count.start(memory.choice().count);
form.addEventListener("submit", () => memory.rememberChoice({ count: count.value }));

form.addEventListener("change", (event) => {
  if (event.target === all) for (const box of topics) box.checked = false;
  refresh();
});
// The browser restores the boxes when the teacher comes back to this page.
window.addEventListener("pageshow", refresh);
