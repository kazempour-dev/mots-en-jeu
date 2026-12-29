// What this browser remembers for the visitor. Nothing here is ever sent to the server.
// An ordinary script, not a module: it runs before the first drawing of the page, so the
// suggestions do not push the page down. The names are listed on the privacy page.
(() => {
  const NAMES = {
    visit: "mej-visite",
    choice: "mej-choix",
    progress: "mej-progres",
    motion: "mej-mouvement",
    theme: "mej-apparence",
    install: "mej-installation",
  };
  const KEPT_DAYS = 90;
  const MAX_RUNS = 5;
  const MAX_TOPICS = 200;
  const OLD_AFTER_DAYS = 14;
  // Older names of the same site, for the settings of the big screen.
  const isOurs = (name) => name.startsWith("mej-") || name.startsWith("sound-");

  function read(name) {
    try {
      return JSON.parse(localStorage.getItem(name));
    } catch {
      // Blocked storage, or a value that something else changed.
      return null;
    }
  }

  function write(name, value) {
    try {
      localStorage.setItem(name, JSON.stringify(value));
      return true;
    } catch {
      return false;
    }
  }

  function erase() {
    try {
      for (const name of Object.keys(localStorage).filter(isOurs)) localStorage.removeItem(name);
      sessionStorage.removeItem("mej-fete");
    } catch {
      // Nothing can be stored, so nothing is left.
    }
    // `chosen` does not exist yet when an old visit is erased at the start.
    if (window.memory) {
      window.memory.setMotion(null);
      window.memory.setTheme("auto");
      window.caches?.keys().then((names) => {
        for (const name of names) if (name.startsWith("mej-app")) caches.delete(name);
      });
      // The next page installs it again: it must not stay without its files.
      navigator.serviceWorker?.getRegistrations().then((all) => {
        for (const registration of all) registration.unregister();
      });
    }
  }

  const today = () => new Date().toLocaleDateString("sv");
  const daysSince = (date) => Math.round((Date.parse(today()) - Date.parse(date)) / 86400000);

  function isWritable() {
    const isWritten = write("mej-essai", 1);
    if (isWritten) localStorage.removeItem("mej-essai");
    return isWritten;
  }

  const visit = read(NAMES.visit);
  if (visit && daysSince(visit) > KEPT_DAYS) erase();

  // Only somebody who stored something needs a date.
  function keep(name, value) {
    write(NAMES.visit, today());
    return write(name, value);
  }
  try {
    if (Object.keys(localStorage).some(isOurs) && read(NAMES.visit) !== today()) {
      write(NAMES.visit, today());
    }
  } catch {
    // The site works without it.
  }

  function choice() {
    const found = read(NAMES.choice);
    return found && typeof found === "object" ? found : {};
  }

  function rememberChoice(values) {
    const before = choice();
    if (!before.off) keep(NAMES.choice, { ...before, ...values });
  }

  function setChoiceKept(isKept) {
    keep(NAMES.choice, isKept ? {} : { off: true });
  }

  function progress() {
    const found = read(NAMES.progress);
    const isValid = found && typeof found === "object" && found.topics;
    return isValid ? found : { answer: "", last: "", topics: {} };
  }

  // The answer to « Garder mes progrès sur cet appareil ? ». « Non » erases what is there.
  function setProgressKept(isKept) {
    keep(NAMES.progress, {
      answer: isKept ? "oui" : "non",
      last: "",
      topics: isKept ? progress().topics : {},
    });
  }

  // `run` is the mark of one practice: the same result page, opened again, counts once.
  function addResults(run, results) {
    const data = progress();
    if (data.answer !== "oui" || data.last === run) return;
    for (const { topic, level, name, right, wrong } of results) {
      const key = `${level}-${topic}`;
      const runs = data.topics[key]?.runs ?? [];
      const kept = [...runs, { right, wrong, date: today() }].slice(-MAX_RUNS);
      data.topics[key] = { topic, level, name, runs: kept };
    }
    const newest = Object.entries(data.topics).sort(([, a], [, b]) =>
      a.runs.at(-1).date < b.runs.at(-1).date ? 1 : -1,
    );
    data.topics = Object.fromEntries(newest.slice(0, MAX_TOPICS));
    data.last = run;
    keep(NAMES.progress, data);
  }

  function topics() {
    return Object.values(progress().topics).map((topic) => {
      const last = topic.runs.at(-1);
      const sum = (field) => topic.runs.reduce((total, run) => total + run[field], 0);
      return { ...topic, last, age: daysSince(last.date), right: sum("right"), wrong: sum("wrong") };
    });
  }

  // First the topics with the most mistakes the last time, then those not seen for a while.
  function suggestions() {
    const share = ({ last }) => last.wrong / (last.right + last.wrong);
    const all = topics();
    const weak = all.filter(({ last }) => last.wrong > 0);
    weak.sort((a, b) => share(b) - share(a) || b.age - a.age);
    const old = all.filter(({ last, age }) => !last.wrong && age >= OLD_AFTER_DAYS);
    old.sort((a, b) => b.age - a.age);
    return { weak, old };
  }

  // « Clair », « Sombre » or « Automatique ». Before the first drawing, so there is no white flash.
  const night = matchMedia("(prefers-color-scheme: dark)");
  let look = read(NAMES.theme);

  function applyTheme() {
    const isDark = look === "sombre" || (look !== "clair" && night.matches);
    document.documentElement.dataset.theme = isDark ? "dark" : "light";
  }

  function forget(name) {
    try {
      localStorage.removeItem(name);
    } catch {
      // Nothing was stored.
    }
  }

  function setTheme(answer) {
    look = answer === "auto" ? null : answer;
    if (look) keep(NAMES.theme, look);
    else forget(NAMES.theme);
    applyTheme();
    document.dispatchEvent(new Event("themechange"));
  }

  const theme = () => look ?? "auto";
  applyTheme();
  night.addEventListener?.("change", applyTheme);

  const isInstallRefused = () => read(NAMES.install) === "non";
  const refuseInstall = () => keep(NAMES.install, "non");

  // The one rule for movement, read by the style sheets (`data-motion`) and by the scripts.
  // The choice of the person wins, then the setting of the device.
  const device = matchMedia("(prefers-reduced-motion: reduce)");
  let chosen = read(NAMES.motion);

  function applyMotion() {
    const isFull = chosen === "oui" || (chosen !== "non" && !device.matches);
    document.documentElement.dataset.motion = isFull ? "full" : "calm";
    document.dispatchEvent(new Event("motionchange"));
  }

  // `null` follows the device again. Without storage the choice lasts as long as the page.
  function setMotion(answer) {
    chosen = answer;
    if (answer) keep(NAMES.motion, answer);
    else forget(NAMES.motion);
    applyMotion();
  }

  // Back to the setting of the device when both agree, so that nothing is stored without need.
  function switchMotion() {
    const wantsFull = document.documentElement.dataset.motion === "calm";
    setMotion(wantsFull !== device.matches ? null : wantsFull ? "oui" : "non");
  }

  // The last celebration, until the tab is closed. The page keeps it when storage is blocked.
  const PARTY = "mej-fete";
  let celebrated = "";
  function isCelebrated(id) {
    try {
      return celebrated === id || sessionStorage.getItem(PARTY) === id;
    } catch {
      return celebrated === id;
    }
  }
  function setCelebrated(id) {
    celebrated = id;
    try {
      sessionStorage.setItem(PARTY, id);
    } catch {
      // It may play again after a refresh.
    }
  }

  const motion = () => chosen;
  applyMotion();
  device.addEventListener?.("change", applyMotion);

  window.memory = {
    theme,
    setTheme,
    isInstallRefused,
    refuseInstall,
    motion,
    setMotion,
    switchMotion,
    isCelebrated,
    setCelebrated,
    isWritable,
    choice,
    rememberChoice,
    setChoiceKept,
    progress,
    setProgressKept,
    addResults,
    topics,
    suggestions,
    erase,
  };
})();
