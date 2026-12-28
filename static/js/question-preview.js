// Show the question as a pupil sees it, while the teacher is writing it.

const section = document.getElementById("live-preview");
const phone = document.getElementById("phone");
const solution = document.getElementById("phone-solution");
const form = document.querySelector(".with-preview form");
const bigScreen = document.getElementById("big-screen");
const checks = document.getElementById("checks");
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

// The same words written differently. Two such choices are probably both right.
const simplify = (text) =>
  text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
const contains = (text, part) => part.length > 2 && ` ${simplify(text)} `.includes(` ${part} `);

function findRightAnswers() {
  if (kind === "texte") return lines();
  if (kind === "ordre") return [lines().join(" ")];
  const number = read("correct_choice");
  if (!number) return [];
  return [kind === "qcm" ? read(`choice_${number}`) : (chosen(`picture_${number}`).text ?? "")];
}

// What the site can notice by itself. Nothing here blocks the teacher.
function findProblems(picture) {
  const problems = [];
  const choices = [1, 2, 3, 4].map((number) =>
    kind === "qcm" ? read(`choice_${number}`) : (chosen(`picture_${number}`).address ?? ""),
  );
  const filled = choices.filter(Boolean);
  if (new Set(filled).size < filled.length) problems.push("Deux choix sont identiques.");
  else if (kind === "qcm" && new Set(filled.map(simplify)).size < filled.length) {
    problems.push("Deux choix ne changent que par un accent, une majuscule ou un signe : les deux seraient-ils justes ?");
  }
  const answers = findRightAnswers().map(simplify).filter(Boolean);
  if (!answers.length) problems.push("La bonne réponse n'est pas encore indiquée.");
  // « Quelle image montre une casserole ? » has to name what the picture shows.
  if (kind !== "qcm_image" && answers.some((answer) => contains(read("statement"), answer))) {
    problems.push("L'énoncé contient la bonne réponse.");
  }
  const label = `${picture.text ?? ""} ${picture.name ?? ""}`;
  if (answers.some((answer) => contains(label, answer))) {
    problems.push("L'image montre peut-être la réponse : son nom ou sa description contient le même mot.");
  }
  if (!read("explanation")) problems.push("L'explication manque. Une phrase aide l'élève à comprendre son erreur.");
  return problems;
}

function drawChecks(picture) {
  const problems = findProblems(picture);
  const items = problems.length
    ? problems.map((text) => create("li", "checks__problem", `⚠ ${text}`))
    : [create("li", "checks__good", "✓ Rien à signaler. Relisez quand même la question à voix haute.")];
  // The same list again would be read aloud at every key.
  if (checks.textContent !== items.map((item) => item.textContent).join("")) checks.replaceChildren(...items);
}

function createStatement() {
  const statement = create("p", "statement");
  (read("statement") || "Votre question").split(/_{2,}/).forEach((part, index) => {
    if (index) statement.append(create("span", "gap"));
    statement.append(part);
  });
  return statement;
}

function draw() {
  const picture = kind === "qcm_image" ? {} : findPicture();
  for (const screen of [phone, bigScreen]) {
    screen.replaceChildren(createStatement());
    if (picture.address) screen.append(createPicture("media__image", picture));
    screen.append(createAnswers());
  }
  drawChecks(picture);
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
