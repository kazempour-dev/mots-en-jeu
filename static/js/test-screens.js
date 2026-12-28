// Shrink each screen to the place it has. CSS alone cannot divide two lengths everywhere.

for (const frame of document.querySelectorAll(".screen__frame")) {
  const screen = frame.firstElementChild;
  new ResizeObserver(() => {
    frame.style.setProperty("--scale", frame.clientWidth / screen.offsetWidth);
  }).observe(frame);
}
