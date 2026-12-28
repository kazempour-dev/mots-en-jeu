// Original music and sounds, made by the browser: there is no sound file to download.
// Only the big screen uses this module.

const memory = {
  volume: Number(localStorage.getItem("volume") ?? 60),
  isMuted: localStorage.getItem("muted") === "yes",
};
let context = null;
let output = null;
let music = null;
let wantsMusic = false;

export const settings = memory;

// A browser stays silent until somebody clicks or types in the page.
export function listenForPermission(onChange) {
  context = new AudioContext();
  output = context.createGain();
  output.connect(context.createDynamicsCompressor()).connect(context.destination);
  applyVolume();
  const report = () => onChange(context.state === "running");
  context.addEventListener("statechange", report);
  report();
  for (const type of ["pointerdown", "keydown"]) {
    document.addEventListener(type, () => context.resume(), { capture: true });
  }
}

export function setVolume(volume) {
  memory.volume = volume;
  localStorage.setItem("volume", volume);
  applyVolume();
}

export function toggleMute() {
  memory.isMuted = !memory.isMuted;
  localStorage.setItem("muted", memory.isMuted ? "yes" : "no");
  applyVolume();
  return memory.isMuted;
}

function applyVolume() {
  // Ears hear in a logarithmic way, so the square makes the slider feel regular.
  const level = memory.isMuted ? 0 : (memory.volume / 100) ** 2;
  output.gain.setTargetAtTime(level, context.currentTime, 0.02);
}

const pitch = (note) => 440 * 2 ** ((note - 69) / 12);

function play(note, { at = 0, length = 0.3, type = "triangle", level = 0.4, to = output } = {}) {
  if (context.state !== "running") return;
  const start = Math.max(context.currentTime, at || context.currentTime);
  const oscillator = context.createOscillator();
  const envelope = context.createGain();
  oscillator.type = type;
  oscillator.frequency.value = pitch(note);
  envelope.gain.setValueAtTime(0.0001, start);
  envelope.gain.exponentialRampToValueAtTime(level, start + 0.012);
  envelope.gain.exponentialRampToValueAtTime(0.0001, start + length);
  oscillator.connect(envelope).connect(to);
  oscillator.start(start);
  oscillator.stop(start + length + 0.02);
}

const tune = (notes, step, options) =>
  notes.forEach((note, index) => {
    if (note) play(note, { at: context.currentTime + 0.02 + index * step, ...options });
  });

export const sounds = {
  count: (left) => play(left === 1 ? 72 : 65, { length: 0.35, type: "square", level: 0.16 }),
  go: () => tune([77, 84], 0.09, { length: 0.5 }),
  hurry: () => play(84, { length: 0.09, type: "square", level: 0.12 }),
  suspense: () => tune([48, 49, 48, 49, 48, 49, 50, 51, 52, 53], 0.11, { length: 0.16, level: 0.35 }),
  right: () => tune([65, 69, 72, 77, 81], 0.085, { length: 0.6 }),
  wrong: () => tune([63, 60, 56], 0.17, { length: 0.45, level: 0.32 }),
  move: () => tune([60, 64, 67, 72, 76], 0.07, { length: 0.18, level: 0.22 }),
  step: (place) => tune([[72, 76, 79], [67, 71, 74], [60, 64, 67]][place], 0.05, { length: 0.8 }),
  fanfare: () => tune([72, 72, 72, 77, 0, 74, 77, 81, 0, 84], 0.13, { length: 0.6, type: "sawtooth", level: 0.14 }),
};

// Lobby music: four bars that come back, with a second melody every other time.
const TEMPO = 0.21;
const BASS = [41, 41, 48, 41, 38, 38, 45, 38, 46, 46, 41, 46, 48, 48, 43, 48];
const MELODIES = [
  [77, 0, 72, 74, 0, 72, 69, 0, 74, 0, 69, 72, 0, 69, 65, 0, 70, 0, 74, 77, 0, 74, 72, 0, 72, 74, 76, 0, 79, 0, 76, 0],
  [69, 72, 0, 77, 0, 76, 77, 0, 69, 0, 74, 0, 77, 74, 0, 0, 82, 0, 81, 77, 0, 74, 77, 0, 79, 0, 76, 0, 72, 0, 0, 0],
];

export function startMusic() {
  wantsMusic = true;
  if (music) return;
  music = context.createGain();
  music.gain.value = 0.5;
  music.connect(output);
  let step = 0;
  let next = 0;
  // Notes are planned a little ahead, so that a busy page never breaks the rhythm.
  music.timer = setInterval(() => {
    if (context.state !== "running") return;
    if (next < context.currentTime) next = context.currentTime + 0.05;
    while (next < context.currentTime + 0.6) {
      const beat = step % 32;
      const note = MELODIES[Math.floor(step / 32) % 2][beat];
      if (note) play(note, { at: next, length: 0.32, level: 0.3, to: music });
      if (beat % 2 === 0) play(BASS[beat / 2], { at: next, length: 0.3, level: 0.5, to: music });
      if (beat % 4 === 2) play(96, { at: next, length: 0.04, type: "square", level: 0.05, to: music });
      step += 1;
      next += TEMPO;
    }
  }, 150);
}

export function stopMusic() {
  if (!wantsMusic) return;
  wantsMusic = false;
  clearInterval(music.timer);
  music.gain.setTargetAtTime(0, context.currentTime, 0.12);
  music = null;
}
