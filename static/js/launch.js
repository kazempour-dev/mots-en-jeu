import "./game-options.js";
import { QuestionCount } from "./question-count.js";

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
