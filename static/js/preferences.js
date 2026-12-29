// « Mes préférences »: see, switch off and erase what this browser remembers.
import { connectMotion } from "./motion.js";

const { memory } = window;
const page = document.querySelector("#preferences");
const status = document.querySelector("#preferences-status");
const choiceBox = page.querySelector("#keep-choice");
const progressBox = page.querySelector("#keep-progress");

function cell(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (tag === "th") element.scope = "row";
  return element;
}

function draw() {
  const { off, level, name, count } = memory.choice();
  choiceBox.checked = !off;
  progressBox.checked = memory.progress().answer === "oui";
  page.querySelector("#last-choice").textContent = level
    ? `Dernier choix : ${level}, ${name || "tous les thèmes"}, ${count} questions.`
    : "Aucun choix gardé.";
  const topics = memory.topics().sort((a, b) => a.age - b.age);
  page.querySelector("#no-progress").hidden = topics.length > 0;
  page.querySelector("#progress").hidden = topics.length === 0;
  page.querySelector("#progress tbody").replaceChildren(
    ...topics.map((topic) => {
      const row = document.createElement("tr");
      const date = new Date(`${topic.last.date}T12:00`).toLocaleDateString("fr-CH", {
        day: "2-digit",
        month: "2-digit",
      });
      row.append(
        cell("th", `${topic.level} · ${topic.name}`),
        cell("td", topic.right),
        cell("td", topic.wrong),
        cell("td", date),
      );
      return row;
    }),
  );
}

function describeMotion() {
  const isMoving = document.documentElement.dataset.motion === "full";
  page.querySelector("#motion-now").textContent = memory.motion()
    ? `Ton choix : ${isMoving ? "avec" : "sans"} animations.`
    : `Comme ton appareil : ${isMoving ? "avec" : "sans"} animations.`;
}

document.addEventListener("motionchange", describeMotion);
describeMotion();
connectMotion(page.querySelector("#motion"));

function say(text) {
  status.textContent = text;
}

choiceBox.addEventListener("change", () => {
  memory.setChoiceKept(choiceBox.checked);
  draw();
  say(choiceBox.checked ? "Ton dernier choix sera gardé." : "Ton dernier choix est effacé.");
});
progressBox.addEventListener("change", () => {
  memory.setProgressKept(progressBox.checked);
  draw();
  say(progressBox.checked ? "Tes progrès seront gardés ici." : "Tes progrès sont effacés.");
});
page.querySelector("#erase").addEventListener("click", () => {
  memory.erase();
  draw();
  say("Tout est effacé sur cet appareil.");
});

if (memory.isWritable()) {
  page.hidden = false;
  draw();
} else document.querySelector("#blocked").hidden = false;
