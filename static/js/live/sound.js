// Music and sounds of the big screen. Written for this site by scripts/compose_sounds.py (CC0).
// Files are loaded from the list `#sounds` of the page, and only when they are needed.

export const LOOPS = {
  "attente-calme": (96 * 60) / 84,
  "attente-energique": (128 * 60) / 118,
  "attente-joueuse": (112 * 60) / 104,
  "question-reflexion": (48 * 60) / 92,
  "question-fil": (64 * 60) / 108,
  "question-chat": (48 * 60) / 100,
};
// Each loop repeats its end before its start, which hides the silence that MP3 adds.
const LOOP_START = 0.15;
export const DEFAULTS = {
  music: 50,
  effects: 70,
  attente: "attente-energique",
  question: "question-reflexion",
};

// The game works without these settings when the browser blocks its storage.
function read(name) {
  try {
    return localStorage.getItem(`sound-${name}`);
  } catch {
    return null;
  }
}
export function save(name, value) {
  try {
    localStorage.setItem(`sound-${name}`, value);
  } catch {
    // The choice lasts until the page is closed.
  }
}

export const settings = {
  music: Number(read("music") ?? DEFAULTS.music),
  effects: Number(read("effects") ?? DEFAULTS.effects),
  isMuted: read("muted") === "yes",
  attente: read("attente") ?? DEFAULTS.attente,
  question: read("question") ?? DEFAULTS.question,
};

let context = null;
let outputs = {};
const files = new Map();
let playing = null;
// The music that this screen should have, even while the browser still refuses to play.
let wanted = "";
let tension = null;

// A browser stays silent until somebody clicks or types in the page.
export function listenForPermission(onChange) {
  context = new AudioContext();
  const master = context.createGain();
  master.connect(context.createDynamicsCompressor()).connect(context.destination);
  outputs = { master, music: context.createGain(), effects: context.createGain() };
  outputs.music.connect(master);
  outputs.effects.connect(master);
  applyVolumes();
  const report = () => onChange(context.state === "running");
  context.addEventListener("statechange", report);
  report();
  for (const type of ["pointerdown", "keydown"]) {
    document.addEventListener(type, () => context.resume(), { capture: true });
  }
}

export function setVolume(kind, volume) {
  settings[kind] = volume;
  save(kind, volume);
  applyVolumes();
}

export function toggleMute() {
  settings.isMuted = !settings.isMuted;
  save("muted", settings.isMuted ? "yes" : "no");
  applyVolumes();
}

function applyVolumes() {
  const set = (gain, level) => gain.gain.setTargetAtTime(level, context.currentTime, 0.02);
  set(outputs.master, settings.isMuted ? 0 : 1);
  // Ears hear in a logarithmic way, so the square makes the slider feel regular.
  set(outputs.music, (settings.music / 100) ** 2);
  set(outputs.effects, (settings.effects / 100) ** 2);
}

function load(name) {
  if (!files.has(name)) {
    const { address } = document.querySelector(`#sounds [data-sound="${name}"]`).dataset;
    const file = fetch(address)
      .then((response) => response.arrayBuffer())
      .then((bytes) => context.decodeAudioData(bytes))
      .catch(() => {
        // A game goes on without its sounds. The next call tries again.
        files.delete(name);
        return null;
      });
    files.set(name, file);
  }
  return files.get(name);
}

// Short sounds are loaded in advance: they must be exactly on time.
export function prepareEffects() {
  for (const { dataset } of document.querySelectorAll("#sounds [data-sound]")) {
    if (!(dataset.sound in LOOPS)) load(dataset.sound);
  }
}

async function start(name, { output = outputs.effects, offset = 0 } = {}) {
  const asked = performance.now();
  const buffer = await load(name);
  // Better no sound than a sound about the previous screen.
  if (!buffer || context.state !== "running" || performance.now() - asked > 600) return null;
  const source = context.createBufferSource();
  source.buffer = buffer;
  const gain = context.createGain();
  source.connect(gain).connect(output);
  source.start(0, offset);
  return { source, gain };
}

function fade(sound, seconds) {
  sound.gain.gain.setTargetAtTime(0, context.currentTime, seconds / 4);
  sound.source.stop(context.currentTime + seconds);
}

export const sounds = Object.fromEntries(
  Object.entries({
    count: "compte",
    go: "depart",
    suspense: "suspense",
    right: "juste",
    wrong: "faux",
    move: "classement",
    streak: "serie",
    fanfare: "podium",
    goal: "objectif",
  }).map(([name, file]) => [name, () => start(file)]),
);
sounds.step = (place) => start(`marche-${place + 1}`);

// `kind` is "attente" or "question". The teacher may have chosen no music.
export async function startMusic(kind) {
  const name = settings[kind];
  if (wanted === name) return;
  stopMusic();
  wanted = name;
  if (!name) return;
  const buffer = await load(name);
  // Another screen may have come in the meantime.
  if (!buffer || wanted !== name || playing) return;
  const source = context.createBufferSource();
  source.buffer = buffer;
  source.loop = true;
  source.loopStart = LOOP_START;
  source.loopEnd = LOOP_START + LOOPS[name];
  const gain = context.createGain();
  gain.gain.setValueAtTime(0, context.currentTime);
  gain.gain.linearRampToValueAtTime(1, context.currentTime + 0.4);
  source.connect(gain).connect(outputs.music);
  source.start(0, LOOP_START);
  playing = { source, gain };
}

export function stopMusic() {
  wanted = "";
  if (playing) fade(playing, 0.6);
  playing = null;
  tension?.then((sound) => sound && fade(sound, 0.15));
  tension = null;
}

// The last five seconds of a question: the music hurries a little under a heartbeat.
export function addTension(secondsLeft) {
  if (tension) return;
  tension = start("tension", { offset: 5 - secondsLeft });
  const { currentTime } = context;
  playing?.source.playbackRate.setValueAtTime(1, currentTime);
  playing?.source.playbackRate.linearRampToValueAtTime(1.08, currentTime + secondsLeft);
}
