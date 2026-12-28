// The name stays in this page: it is never sent or stored.
const name = document.querySelector("#pupil");
const title = document.querySelector("#award-title");

function draw() {
  document.querySelector("#shown-name").textContent = name.value.trim() || "…";
  document.querySelector("#shown-title").textContent = title.value;
}

name.addEventListener("input", draw);
title.addEventListener("change", draw);
draw();
