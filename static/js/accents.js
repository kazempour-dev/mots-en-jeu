// Buttons that type accented letters into a text field.
export function connectAccents(input) {
  for (const button of document.querySelectorAll("[data-letter]")) {
    // Keep the keyboard of the phone open.
    button.addEventListener("pointerdown", (event) => event.preventDefault());
    button.addEventListener("click", () => {
      input.setRangeText(button.dataset.letter, input.selectionStart, input.selectionEnd, "end");
      input.focus();
    });
  }
}
