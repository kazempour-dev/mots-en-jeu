// Prevent a double click from sending the same form twice.
document.addEventListener("submit", (event) => {
  const button = event.submitter;
  if (!(button instanceof HTMLButtonElement)) return;
  // Wait until the form data is built: a disabled button would not send its own name.
  setTimeout(() => {
    button.dataset.label = button.innerHTML;
    button.disabled = true;
    button.textContent = "Un instant…";
  });
});

// The browser may restore the page with its disabled button when going back.
window.addEventListener("pageshow", () => {
  for (const button of document.querySelectorAll("button[data-label]")) {
    button.innerHTML = button.dataset.label;
    button.disabled = false;
    delete button.dataset.label;
  }
});
