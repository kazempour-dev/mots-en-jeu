// Remember the last level, topic and number of questions, on this device only.
const form = document.querySelector("#practice-start");
const { memory } = window;
const { count } = memory.choice();

const saved = form.querySelector(`[name="count"][value="${Number(count)}"]`);
// After an error, the page shows what was sent.
if (saved && !form.querySelector(".form-errors")) saved.checked = true;

form.addEventListener("submit", () => {
  const topic = form.querySelector('[name="topic"]:checked');
  memory.rememberChoice({
    level: form.elements.niveau.value,
    topic: topic?.value ?? "",
    name: topic?.dataset.name ?? "",
    count: Number(form.querySelector('[name="count"]:checked')?.value) || 10,
  });
});
