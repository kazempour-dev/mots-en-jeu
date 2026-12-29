// The galaxy of words: French letters drift like stars and sometimes form a short word.
// Only decoration. It starts late, stops when nobody sees it and never listens to a tap for itself.

import { isCalm } from "./live/effects.js";

const LETTERS = [..."éèêëàâçœîïôûùaeiouéçœàjlmnrstvb"];
const FRAME = 1000 / 30;
const SIZE = 48; // Letters are written at one size, then scaled: the browser keeps their shape.
// A canvas does not take the replacement font of the page: without a list it writes in Times.
const FONT = `700 ${SIZE}px Outfit, "Outfit Wait", Arial, Helvetica, sans-serif`;
const REACH = 110; // How far a mouse or a finger pushes the letters, in pixels.
const EDGE = 26; // Letters fade over this distance around a text.
const HOLD = 3200;
const PAUSE = 3800;

const isWeak = () =>
  navigator.connection?.saveData ||
  matchMedia("(prefers-reduced-data: reduce)").matches ||
  (navigator.deviceMemory ?? 8) <= 2 ||
  (navigator.hardwareConcurrency ?? 8) <= 2;

const between = (low, high) => low + Math.random() * (high - low);
const drift = () => ({ vx: between(-9, 9), vy: between(-6, 6) });
const pick = (list) => list[Math.floor(Math.random() * list.length)];

export class Sky {
  #canvas;
  #pen;
  #texts;
  #stars = [];
  #calm = [];
  #word = null;
  #pointer = null;
  #isWanted = true;
  #isSeen = true;
  #isTooSlow = isWeak();
  #isStill = isCalm() || isWeak();
  #isReady = false;
  #request = 0;
  #last = 0;
  #measured = 0;
  #slow = 0;
  #said = "";

  // `texts`: the elements that the letters leave readable.
  constructor(canvas, texts, { isWanted = true } = {}) {
    this.#canvas = canvas;
    this.#pen = canvas.getContext("2d");
    this.#texts = texts;
    this.#isWanted = isWanted;
    canvas.dataset.state = "waiting";
    const begin = () => (window.requestIdleCallback ?? setTimeout)(() => this.#begin());
    if (document.readyState === "complete") begin();
    else addEventListener("load", begin, { once: true });
  }

  // The big screen shows the sky in the lobby and on the podium only.
  show(isWanted, words) {
    if (words) this.#canvas.dataset.words = words;
    if (isWanted === this.#isWanted) return;
    this.#isWanted = isWanted;
    this.#word = null;
    for (const star of this.#stars) star.goal = null;
    this.#update();
  }

  #begin() {
    // A slow or missing font never keeps the sky empty. It is drawn again when the font arrives.
    const own = `700 ${SIZE}px Outfit`;
    if (!document.fonts.check(own)) {
      document.fonts.load(own).then(() => this.#fit(), () => {});
    }
    this.#isReady = true;
    new ResizeObserver(() => this.#fit()).observe(this.#canvas);
    new IntersectionObserver(([entry]) => {
      this.#isSeen = entry.isIntersecting;
      this.#update();
    }).observe(this.#canvas);
    document.addEventListener("visibilitychange", () => this.#update());
    document.addEventListener("motionchange", () => {
      this.#isStill = isCalm() || this.#isTooSlow;
      // The still picture had stopped every letter.
      if (!this.#isStill) for (const star of this.#stars) Object.assign(star, drift());
      this.#update();
    });
    const follow = ({ clientX, clientY }) => {
      const box = this.#canvas.getBoundingClientRect();
      this.#pointer = { x: clientX - box.left, y: clientY - box.top };
    };
    const forget = () => (this.#pointer = null);
    addEventListener("pointermove", follow, { passive: true });
    addEventListener("pointerdown", follow, { passive: true });
    for (const end of ["pointerup", "pointercancel"]) {
      addEventListener(end, (event) => event.pointerType !== "mouse" && forget(), { passive: true });
    }
    document.documentElement.addEventListener("pointerleave", forget);
    this.#fit();
  }

  #fit() {
    const { clientWidth: width, clientHeight: height } = this.#canvas;
    if (!width || !height) return;
    const ratio = Math.min(devicePixelRatio, 1.5);
    this.#canvas.width = Math.round(width * ratio);
    this.#canvas.height = Math.round(height * ratio);
    const [oldWidth, oldHeight] = [this.width ?? width, this.height ?? height];
    Object.assign(this, { width, height, ratio });
    this.#pen.font = FONT;
    this.#pen.textAlign = "center";
    this.#pen.textBaseline = "middle";
    const count = width < 700 ? 25 : 60;
    for (const star of this.#stars) {
      star.x *= width / oldWidth;
      star.y *= height / oldHeight;
    }
    while (this.#stars.length < count) this.#stars.push(this.#create());
    this.#stars.length = count;
    this.#canvas.dataset.letters = count;
    this.#word = null;
    for (const star of this.#stars) star.goal = null;
    this.#measured = 0;
    this.#update();
  }

  #create() {
    const style = getComputedStyle(this.#canvas);
    const colour = (name) => style.getPropertyValue(name);
    const depth = Math.random();
    const names = ["--paper", "--paper", "--petrol-line", "--petrol-line", "--petrol-line"];
    return {
      letter: pick(LETTERS),
      next: "",
      x: between(0, this.width),
      y: between(0, this.height),
      ...drift(),
      scale: (this.width < 700 ? 0.32 : 0.4) + depth * 0.45,
      light: 0.3 + depth * 0.45,
      seen: 0,
      tilt: between(-0.3, 0.3),
      colour: colour(pick([...names, "--yellow", "--coral"])),
      goal: null,
    };
  }

  #update() {
    if (!this.#isReady) return;
    const isMoving = this.#isWanted && this.#isSeen && !document.hidden;
    cancelAnimationFrame(this.#request);
    this.#canvas.hidden = !this.#isWanted;
    if (this.#isStill && this.#isWanted) this.#drawStill();
    else if (isMoving) {
      this.#last = performance.now();
      this.#slow = 0;
      this.#request = requestAnimationFrame(this.#turn);
    }
    this.#canvas.dataset.state = !isMoving ? "stopped" : this.#isStill ? "still" : "moving";
  }

  #turn = (now) => {
    this.#request = requestAnimationFrame(this.#turn);
    const past = now - this.#last;
    // Two milliseconds of tolerance: screens do not refresh at exact times.
    if (past < FRAME - 2) return;
    this.#last = now;
    // A device that cannot follow keeps a picture instead.
    this.#slow = Math.max(0, this.#slow + (past > 60 ? 1 : -0.5));
    if (this.#slow > 20) {
      this.#isTooSlow = this.#isStill = true;
      this.#update();
      this.#canvas.dispatchEvent(new Event("still"));
      return;
    }
    if (now - this.#measured > 500) {
      this.#measure();
      this.#measured = now;
    }
    this.#speak(now);
    this.#move(Math.min(past, 100) / 1000);
    this.#draw();
  };

  #measure() {
    const box = this.#canvas.getBoundingClientRect();
    this.#calm = [...document.querySelectorAll(this.#texts)]
      .map((element) => element.getBoundingClientRect())
      .filter(({ width, height }) => width && height)
      .map((rect) => ({
        left: rect.left - box.left,
        right: rect.right - box.left,
        top: rect.top - box.top,
        bottom: rect.bottom - box.top,
      }));
  }

  // Every few seconds a word appears where there is room for it.
  #speak(now) {
    this.#word ??= { ends: now + 1500, isFormed: false };
    if (now < this.#word.ends) return;
    if (this.#word.isFormed) {
      for (const star of this.#stars) {
        if (!star.goal) continue;
        star.goal = null;
        star.vx = between(-40, 40);
        star.vy = between(-40, 40);
      }
      this.#word = { ends: now + PAUSE, isFormed: false };
    } else {
      this.#word = { ends: now + (this.#form() ? HOLD : 1000), isFormed: true };
    }
  }

  #form() {
    const words = this.#canvas.dataset.words.split(" ").filter((word) => word !== this.#said);
    const letters = [...(this.#said = pick(words))];
    const largest = this.width < 700 ? 0.85 : Math.min(2, this.width / 800);
    for (const scale of [largest, largest * 0.7]) {
      const widths = letters.map((letter) => this.#pen.measureText(letter).width * scale * 1.06);
      const width = widths.reduce((sum, part) => sum + part, 0);
      const height = SIZE * scale;
      const place = this.#findRoom(width, height);
      if (!place) continue;
      let x = place.x;
      const free = [...this.#stars];
      letters.forEach((letter, index) => {
        const goal = { x: x + widths[index] / 2, y: place.y + height / 2, scale };
        x += widths[index];
        const near = (star) => (star.x - goal.x) ** 2 + (star.y - goal.y) ** 2;
        const star = free.reduce((best, other) => (near(other) < near(best) ? other : best));
        free.splice(free.indexOf(star), 1);
        star.goal = goal;
        star.next = letter;
      });
      return true;
    }
    return false;
  }

  #findRoom(width, height) {
    const gap = 14;
    for (let n = 0; n < 60; n += 1) {
      const x = between(gap, this.width - width - gap);
      const y = between(gap, this.height - height - gap);
      if (x < gap || y < gap) return null;
      const isFree = this.#calm.every(
        ({ left, right, top, bottom }) =>
          x + width + EDGE < left || x > right + EDGE || y + height + gap < top || y > bottom + gap,
      );
      if (isFree) return { x, y };
    }
    return null;
  }

  // 0 behind a text, 1 away from it.
  #room(star) {
    let room = 1;
    for (const { left, right, top, bottom } of this.#calm) {
      const far = Math.max(left - star.x, star.x - right, top - star.y, star.y - bottom);
      room = Math.min(room, Math.max(0, (far - 8) / EDGE));
    }
    return room;
  }

  #move(time) {
    for (const star of this.#stars) {
      if (star.goal) {
        const pull = 1 - Math.exp(-3.2 * time);
        star.x += (star.goal.x - star.x) * pull;
        star.y += (star.goal.y - star.y) * pull;
      } else {
        star.x += star.vx * time;
        star.y += star.vy * time;
        // After a word the letters slow down again.
        const speed = Math.hypot(star.vx, star.vy);
        if (speed > 11) {
          star.vx *= 1 - 0.8 * time;
          star.vy *= 1 - 0.8 * time;
        }
        const margin = 30;
        if (star.x < -margin) star.x = this.width + margin;
        else if (star.x > this.width + margin) star.x = -margin;
        if (star.y < -margin) star.y = this.height + margin;
        else if (star.y > this.height + margin) star.y = -margin;
      }
      if (this.#pointer) {
        const x = star.x - this.#pointer.x;
        const y = star.y - this.#pointer.y;
        const far = Math.hypot(x, y) || 1;
        if (far < REACH) {
          const push = ((REACH - far) / far) * 1.8 * time;
          star.x += x * push;
          star.y += y * push;
        }
      }
      // A letter that must change goes out, then comes back as the new one.
      const isChanging = star.next && star.next !== star.letter;
      const light = isChanging ? 0 : star.goal ? 1 : star.light * this.#room(star);
      star.seen += (light - star.seen) * (1 - Math.exp(-(isChanging ? 9 : 3) * time));
      if (isChanging && star.seen < 0.06) star.letter = star.next;
      if (!isChanging) star.next = "";
      const scale = star.goal?.scale;
      star.drawn ??= star.scale;
      star.drawn += ((scale ?? star.scale) - star.drawn) * (1 - Math.exp(-3 * time));
      star.turned ??= star.tilt;
      star.turned += ((star.goal ? 0 : star.tilt) - star.turned) * (1 - Math.exp(-3 * time));
    }
  }

  #draw() {
    const pen = this.#pen;
    pen.setTransform(1, 0, 0, 1, 0, 0);
    pen.clearRect(0, 0, this.#canvas.width, this.#canvas.height);
    for (const star of this.#stars) {
      if (star.seen < 0.02) continue;
      const size = star.drawn * this.ratio;
      const cos = Math.cos(star.turned) * size;
      const sin = Math.sin(star.turned) * size;
      pen.setTransform(cos, sin, -sin, cos, star.x * this.ratio, star.y * this.ratio);
      pen.globalAlpha = star.seen;
      pen.fillStyle = star.colour;
      pen.fillText(star.letter, 0, 0);
    }
  }

  // One picture with one word, for people and devices that need it.
  #drawStill() {
    this.#measure();
    if (!this.#stars.some((star) => star.goal)) this.#form();
    for (let n = 0; n < 60; n += 1) {
      for (const star of this.#stars) if (!star.goal) star.vx = star.vy = 0;
      this.#move(0.1);
    }
    this.#draw();
  }
}
