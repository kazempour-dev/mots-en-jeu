// The result of a practice. The history is kept only after « Oui », and only in this browser.
const box = document.querySelector("#keep-progress");
const { memory } = window;

const results = [...document.querySelectorAll("[data-result]")].map(({ dataset }) => ({
  topic: Number(dataset.topic),
  level: dataset.level,
  name: dataset.name,
  right: Number(dataset.right),
  wrong: Number(dataset.wrong),
}));
const { answer } = memory.progress();

if (answer === "oui") memory.addResults(box.dataset.run, results);
else if (!answer && memory.isWritable()) box.hidden = false;

box.addEventListener("click", ({ target }) => {
  const button = target.closest("[data-answer]");
  if (!button) return;
  const isKept = button.dataset.answer === "oui";
  memory.setProgressKept(isKept);
  if (isKept) memory.addResults(box.dataset.run, results);
  box.querySelector("[data-question]").hidden = true;
  const thanks = box.querySelector(`[data-after="${button.dataset.answer}"]`);
  thanks.hidden = false;
  thanks.focus();
});
