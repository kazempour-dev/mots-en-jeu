// Build a sentence by tapping its words. No drag and drop, so it also works with a keyboard.
export class WordOrder {
  constructor(root) {
    this.bank = root.querySelector("[data-bank]");
    this.sentence = root.querySelector("[data-sentence]");
    this.clearButton = root.querySelector("[data-clear]");
    this.clearButton.addEventListener("click", () => {
      this.places = [];
      this.draw();
      this.bank.querySelector("button")?.focus();
    });
  }

  // A place is the position of a word in this list, starting at 1.
  start(words) {
    this.words = words;
    this.places = [];
    this.isLocked = false;
    this.bank.replaceChildren(
      ...words.map((word, index) => {
        const button = this.createWord(word);
        button.addEventListener("click", () => this.pick(index + 1));
        return button;
      }),
    );
    this.draw();
  }

  get isComplete() {
    return this.places.length === this.words.length;
  }

  lock(isLocked) {
    this.isLocked = isLocked;
    this.draw();
  }

  pick(place) {
    this.places.push(place);
    this.draw();
    // The tapped button is now disabled, so the focus must go somewhere useful.
    (this.bank.querySelector("button:enabled") ?? this.sentence.lastElementChild).focus();
  }

  putBack(place) {
    this.places = this.places.filter((item) => item !== place);
    this.draw();
    this.bank.children[place - 1].focus();
  }

  draw() {
    [...this.bank.children].forEach((button, index) => {
      button.disabled = this.isLocked || this.places.includes(index + 1);
    });
    this.sentence.replaceChildren(
      ...this.places.map((place) => {
        const button = this.createWord(this.words[place - 1]);
        button.setAttribute("aria-label", `${this.words[place - 1]} – retirer`);
        button.disabled = this.isLocked;
        button.addEventListener("click", () => this.putBack(place));
        return button;
      }),
    );
    this.clearButton.disabled = this.isLocked || this.places.length === 0;
  }

  createWord(text) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "word";
    button.textContent = text;
    return button;
  }
}
