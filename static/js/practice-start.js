// Remember the last level, topic and number of questions, on this device only.
import { QuestionCount } from "./question-count.js";

const form = document.querySelector("#practice-start");
const { memory } = window;
const count = new QuestionCount();

const chosen = () => form.querySelector('[name="topic"]:checked');
const update = () => count.setAvailable(Number(chosen()?.dataset.count));

// After an error, the page shows what was sent.
if (!form.querySelector(".form-errors, .errorlist")) count.start(memory.choice().count);
update();
form.addEventListener("change", update);
// The browser restores the cards when somebody comes back to this page.
window.addEventListener("pageshow", update);

form.addEventListener("submit", () => {
  const topic = chosen();
  memory.rememberChoice({
    level: form.elements.niveau.value,
    topic: topic?.value ?? "",
    name: topic?.dataset.name ?? "",
    count: count.value || 10,
  });
});
