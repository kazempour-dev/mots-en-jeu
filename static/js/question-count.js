// The number of questions: minus, plus, a typed number and a slider, always the same value.
// Without this script the page has an ordinary number field, and the server checks it.

const plural = (count, word) => `${count} ${word}${count > 1 ? "s" : ""}`;

export class QuestionCount {
  #box;
  #input;
  #slider;
  #lowered;
  #limits;
  #available;
  // What the person asked for. It comes back when there are enough questions again.
  #wished;

  constructor(box = document.querySelector("[data-question-count]")) {
    this.#box = box;
    this.#input = box.querySelector('input[type="number"]');
    this.#slider = box.querySelector('input[type="range"]');
    this.#lowered = box.querySelector("[data-lowered]");
    const { minimum, maximum, available } = box.dataset;
    this.#limits = { minimum: Number(minimum), maximum: Number(maximum) };
    this.#available = Number(available);
    this.#wished = this.value || 10;
    for (const button of box.querySelectorAll("[data-step]")) {
      button.addEventListener("click", () => this.#ask(this.value + Number(button.dataset.step)));
    }
    this.#slider.addEventListener("input", () => this.#ask(this.#slider.valueAsNumber));
    // While somebody types « 1 » before « 12 », nothing is corrected.
    this.#input.addEventListener("input", () => {
      if (this.#input.validity.valid && this.value) this.#ask(this.value, { isTyping: true });
    });
    this.#input.addEventListener("change", () => this.#ask(this.value));
    if (!box.querySelector(".errorlist")) this.#draw();
  }

  get value() {
    return Math.trunc(this.#input.valueAsNumber) || 0;
  }

  // The last number of this device, before the person changes anything.
  start(count) {
    if (Number.isInteger(count) && count > 0) this.#ask(count, { isQuiet: true });
  }

  // Other cards were chosen, so other questions are possible.
  setAvailable(count) {
    if (count === this.#available) return;
    this.#available = count;
    this.#draw();
  }

  set isOff(isOff) {
    for (const control of this.#box.querySelectorAll("input, button")) control.disabled = isOff;
  }

  get #range() {
    const highest = Math.max(1, Math.min(this.#limits.maximum, this.#available));
    return { lowest: Math.min(this.#limits.minimum, highest), highest };
  }

  #ask(count, { isTyping = false, isQuiet = false } = {}) {
    this.#wished = Math.max(this.#range.lowest, count);
    this.#draw({ isTyping, isQuiet });
    // A number that was never possible is not kept as a wish.
    if (this.#wished > this.#limits.maximum) this.#wished = this.#limits.maximum;
  }

  #draw({ isTyping = false, isQuiet = false } = {}) {
    const { lowest, highest } = this.#range;
    const count = Math.min(highest, Math.max(lowest, this.#wished));
    for (const field of [this.#input, this.#slider]) {
      field.min = lowest;
      field.max = highest;
    }
    if (!isTyping) this.#input.value = count;
    this.#slider.value = count;
    this.#input.removeAttribute("aria-invalid");
    const [less, more] = this.#box.querySelectorAll("[data-step]");
    less.setAttribute("aria-disabled", String(count <= lowest));
    more.setAttribute("aria-disabled", String(count >= highest));
    const available = this.#available;
    this.#box.querySelector("[data-available-text]").textContent =
      `${plural(available, "question")} ${available > 1 ? "disponibles" : "disponible"}`;
    const minutes = Math.max(1, Math.round((count * Number(this.#box.dataset.seconds)) / 60));
    this.#box.querySelector("[data-time]").textContent = `, environ ${plural(minutes, "minute")}`;
    const isLowered = this.#wished > count && !isQuiet;
    const text = isLowered ? `Nombre réduit à ${count} : il n'y a pas plus de questions possibles pour ce choix.` : "";
    if (this.#lowered.textContent !== text) this.#lowered.textContent = text;
  }
}
