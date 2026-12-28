// Show at once the picture that a teacher chooses, from the library or from their device.

function createPreview(control) {
  const image = document.createElement("img");
  image.className = "image-preview";
  image.hidden = true;
  control.after(image);
  return (address, text) => {
    image.hidden = !address;
    image.alt = text;
    if (address) image.src = address;
  };
}

for (const select of document.querySelectorAll("select[data-pictures]")) {
  const show = createPreview(select);
  const draw = () => {
    const { address, text } = select.selectedOptions[0]?.dataset ?? {};
    show(address, text ?? "");
  };
  select.addEventListener("change", draw);
  // The browser may restore another choice when going back.
  addEventListener("pageshow", draw);
}

for (const input of document.querySelectorAll('input[type="file"][data-pictures]')) {
  const show = createPreview(input);
  input.addEventListener("change", () => {
    const [file] = input.files;
    if (!file?.type.startsWith("image/")) return show("", "");
    // The Content Security Policy allows data addresses for images, but not blob ones.
    const reader = new FileReader();
    reader.addEventListener("load", () => show(reader.result, "Aperçu de l'image choisie"));
    reader.readAsDataURL(file);
  });
}
