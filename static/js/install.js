// The installed application: its service worker, and a discreet offer in the footer.
const { memory } = window;
const address = document.querySelector('meta[name="service-worker"]').content;
const links = document.querySelectorAll("[data-install]");
const now = document.querySelector("#install-now");

if ("serviceWorker" in navigator) {
  if (address) {
    // Never from the memory of the browser: a repaired version must arrive at once.
    navigator.serviceWorker.register(address, { updateViaCache: "none" }).catch(() => {});
  } else {
    navigator.serviceWorker.getRegistrations().then((all) => {
      for (const registration of all) registration.unregister();
    });
    window.caches?.keys().then((names) => {
      for (const name of names) if (name.startsWith("mej-app-")) caches.delete(name);
    });
  }
}

const isInstalled =
  matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
const isApple =
  /iPhone|iPad|iPod/.test(navigator.userAgent) ||
  (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
let offer = null;

function draw() {
  // Safari has no offer of its own: there the link opens the guide.
  const isPossible = address && !isInstalled && (offer || isApple);
  for (const link of links) link.hidden = !isPossible || memory.isInstallRefused();
  if (now) now.hidden = !offer;
}

async function install(event) {
  if (!offer) return;
  event.preventDefault();
  offer.prompt();
  const { outcome } = await offer.userChoice;
  // The browser accepts one question for each offer.
  offer = null;
  if (outcome !== "accepted") memory.refuseInstall();
  draw();
}

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  offer = event;
  draw();
});
window.addEventListener("appinstalled", () => {
  offer = null;
  for (const link of links) link.hidden = true;
});
for (const link of links) link.querySelector("a").addEventListener("click", install);
now?.addEventListener("click", install);

const refuse = document.querySelector("#install-refuse");
if (refuse) {
  refuse.hidden = isInstalled || memory.isInstallRefused();
  refuse.addEventListener("click", () => {
    memory.refuseInstall();
    refuse.hidden = true;
    document.querySelector("#install-status").textContent = "D'accord, le site ne le propose plus.";
    draw();
  });
  const own = isApple ? "apple" : /Android/.test(navigator.userAgent) ? "android" : "computer";
  document.querySelector(`[data-device="${own}"]`).open = true;
}
draw();
