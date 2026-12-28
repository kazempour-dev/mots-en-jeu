// On the cards of a new quiz: hide the topics that have nothing at the chosen levels, and keep
// « Tous les thèmes » and the other topics apart. Without this script, the server checks the same.
const form = document.querySelector("[data-topic-cards]");
const levels = [...form.querySelectorAll('[name="levels"]')];
const topics = [...form.querySelectorAll('[name="topics"]')];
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
}

form.addEventListener("change", (event) => {
  if (event.target === all) for (const box of topics) box.checked = false;
  refresh();
});
// The browser restores the boxes when the teacher comes back to this page.
window.addEventListener("pageshow", refresh);
