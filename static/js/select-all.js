// "Select the whole page" only exists with JavaScript, so the page reveals it here.
const master = document.querySelector("[data-select-all]");

if (master) {
  const boxes = [...document.querySelectorAll('input[name="question"]')];
  const update = () => {
    const checked = boxes.filter((box) => box.checked).length;
    master.checked = checked === boxes.length;
    master.indeterminate = checked > 0 && checked < boxes.length;
  };
  master.closest("label").hidden = false;
  master.addEventListener("change", () => {
    for (const box of boxes) box.checked = master.checked;
  });
  for (const box of boxes) box.addEventListener("change", update);
  update();
}
