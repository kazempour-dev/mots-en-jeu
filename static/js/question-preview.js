// Show the question as a pupil sees it, while the teacher is writing it.

const section = document.getElementById("live-preview");
const phone = document.getElementById("phone");
const solution = document.getElementById("phone-solution");
const form = document.querySelector(".with-preview form");
const { kind } = section.dataset;

const read = (name) => form.elements[name]?.value.trim() ?? "";
const chosen = (name) => form.elements[name]?.selectedOptions?.[0]?.dataset ?? {};

function create(tag, className, text = "") {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

function createPicture(className, { address, text }) {
  const image = create("img", className);
  image.src = address;
  image.alt = text ?? "";
  return image;
}

function findPicture() {
  // A new file replaces the choice of the list. `image-preview.js` has already read it.
  const file = form.elements["nouvelle-file"];
  const sent = file?.files.length ? file.nextElementSibling : null;
  if (sent?.src && !sent.hidden) return { address: sent.src, text: sent.alt };
  const own = chosen("image");
  return own.address ? own : chosen("topic");
}

function createChoice(number, content) {
  const choice = create("div", "answer");
  choice.append(create("span", "answer__letter", "ABCD"[number - 1]), content);
  return choice;
}

const lines = () => read("answers").split("\n").map((line) => line.trim()).filter(Boolean);
// Any fixed order that differs from the answer. The real game shuffles the words.
const mix = (words) => [...words.filter((_, n) => n % 2), ...words.filter((_, n) => n % 2 === 0)];

function createAnswers() {
  const numbers = [1, 2, 3, 4];
  if (kind === "qcm") {
    const list = create("div", "answers");
    for (const number of numbers) {
      const text = read(`choice_${number}`);
      if (text || number < 3) list.append(createChoice(number, create("span", "", text || "…")));
    }
    return list;
  }
  if (kind === "qcm_image") {
    const list = create("div", "answers answers--pictures");
    for (const number of numbers) {
      const picture = chosen(`picture_${number}`);
      const content = picture.address
        ? createPicture("answer__picture", picture)
        : create("span", "", "…");
      list.append(createChoice(number, content));
    }
    return list;
  }
  if (kind === "ordre") {
    const list = create("p", "phone__words");
    for (const word of mix(lines())) list.append(create("span", "phone__word", word));
    return list;
  }
  return create("p", "phone__field", "Ta réponse");
}

function describeSolution() {
  if (kind === "ordre") return lines().join(" ");
  if (kind === "texte") return lines().join(" ou ");
  const number = read("correct_choice");
  if (!number) return "";
  const letter = "ABCD"[number - 1];
  const text = kind === "qcm" ? read(`choice_${number}`) : "";
  return text ? `${letter} – ${text}` : letter;
}

function draw() {
  const picture = kind === "qcm_image" ? {} : findPicture();
  const statement = create("p", "statement");
  (read("statement") || "Votre question").split(/_{2,}/).forEach((part, index) => {
    if (index) statement.append(create("span", "gap"));
    statement.append(part);
  });
  phone.replaceChildren(statement);
  if (picture.address) phone.append(createPicture("media__image", picture));
  phone.append(createAnswers());
  const answer = describeSolution();
  const label = create("strong", "", "Bonne réponse : ");
  solution.replaceChildren(label, answer || "pas encore choisie");
  if (read("explanation")) {
    solution.append(document.createElement("br"), create("strong", "", "Explication : "));
    solution.append(read("explanation"));
  }
}

form.addEventListener("input", draw);
form.addEventListener("change", draw);
// The picture of a new file arrives a moment later, and the browser may restore the form.
form.addEventListener("load", draw, true);
addEventListener("pageshow", draw);
section.hidden = false;
draw();
