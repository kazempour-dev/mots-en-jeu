// The guided tour of the dashboard: a few steps in a dialog, which can be skipped and restarted.

const dialog = document.querySelector("#tour");
const steps = [...dialog.querySelectorAll("[data-step]")];
const button = (name) => dialog.querySelector(`[data-tour="${name}"]`);
let current = 0;

function show(number) {
  current = number;
  steps.forEach((step, index) => {
    step.hidden = index !== number;
  });
  const isLast = number === steps.length - 1;
  button("next").textContent = isLast ? "Terminer" : "Suivant";
  button("back").hidden = number === 0;
  button("skip").hidden = isLast;
  steps[number].querySelector("h2").focus();
}

function start() {
  dialog.showModal();
  show(0);
}

button("next").addEventListener("click", () => {
  if (current === steps.length - 1) dialog.close();
  else show(current + 1);
});
button("back").addEventListener("click", () => show(current - 1));
button("skip").addEventListener("click", () => dialog.close());

// Also after the Escape key. Without network, the tour simply comes back next time.
dialog.addEventListener("close", () => {
  const body = new FormData();
  body.set("csrfmiddlewaretoken", dialog.querySelector("input").value);
  fetch(dialog.dataset.finish, { method: "POST", body }).catch(() => {});
});

const again = document.querySelector("#start-tour");
again.hidden = false;
again.addEventListener("click", start);
if ("starts" in dialog.dataset) start();
