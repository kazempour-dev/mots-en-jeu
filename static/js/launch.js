// Shows only the options of the chosen mode. Without JavaScript, everything stays visible.

const mode = document.querySelector("#id_mode");
const options = { equipes: "#id_team_count", evaluation: "#id_is_shuffled" };

function update() {
  for (const [name, selector] of Object.entries(options)) {
    document.querySelector(selector).closest(".field").hidden = mode.value !== name;
  }
  for (const item of document.querySelectorAll("[data-mode]")) {
    item.hidden = item.dataset.mode !== mode.value;
  }
}

mode.addEventListener("change", update);
update();
