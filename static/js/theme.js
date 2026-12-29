// « Clair », « Sombre », « Automatique »: in the header, and on « Mes préférences ».
const { memory } = window;
const choices = document.querySelectorAll("[data-theme-choice]");

function draw() {
  for (const choice of choices) choice.checked = choice.value === memory.theme();
}

for (const choice of choices) {
  choice.addEventListener("change", () => {
    memory.setTheme(choice.value);
  });
}
document.addEventListener("themechange", draw);
// The browser keeps old values when somebody comes back to a page.
window.addEventListener("pageshow", draw);
draw();

// The menu closes with Escape, or with a touch elsewhere.
const menu = document.querySelector(".theme-menu details");
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || !menu?.open) return;
  menu.open = false;
  menu.querySelector("summary").focus();
});
document.addEventListener("click", (event) => {
  if (menu?.open && !menu.contains(event.target)) menu.open = false;
});
