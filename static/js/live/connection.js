// WebSocket with automatic reconnection and a clock aligned with the server.
// The protocol is described in docs/protocol.md.

const RETRY_DELAYS = [500, 1000, 2000, 4000, 5000];
const PING_INTERVAL = 5000;
const SILENCE_LIMIT = 11000;
// The server closes with 44xx when connecting again would be useless.
const isFinal = (code) => code >= 4400 && code < 4500;

export class Connection {
  constructor(path, { onMessage, onStatus }) {
    const scheme = location.protocol === "https:" ? "wss:" : "ws:";
    this.address = `${scheme}//${location.host}${path}`;
    this.onMessage = onMessage;
    this.onStatus = onStatus;
    this.version = 0;
    this.attempt = 0;
    this.clockOffset = 0;
    this.bestDelay = Infinity;
    this.open();
    setInterval(() => this.beat(), PING_INTERVAL);
    // Phones suspend timers while locked, so check at once when the page is back.
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) this.beat();
    });
  }

  open() {
    const socket = new WebSocket(this.address);
    this.socket = socket;
    this.lastHeard = Date.now();
    // A replaced connection may still speak, minutes later. Ignore it.
    const listen = (name, action) =>
      socket.addEventListener(name, (event) => {
        if (socket === this.socket) action(event);
      });
    listen("message", (event) => this.receive(JSON.parse(event.data)));
    listen("open", () => this.beat());
    listen("close", (event) => this.closed(event.code));
  }

  send(type, data = {}) {
    if (this.socket.readyState !== WebSocket.OPEN) return false;
    this.socket.send(JSON.stringify({ v: 1, type, data }));
    return true;
  }

  now() {
    return Date.now() + this.clockOffset;
  }

  receive({ type, data }) {
    this.lastHeard = Date.now();
    if (type === "pong") {
      this.adjustClock(data);
      // A newer version means that a message was lost on the way.
      if (data.version > this.version) this.send("state.request");
      return;
    }
    if (type === "state") {
      if (data.version < this.version) return;
      this.version = data.version;
      this.attempt = 0;
      if (this.bestDelay === Infinity) this.clockOffset = data.server_time - Date.now();
      this.onStatus("connected");
    }
    this.onMessage(type, data);
  }

  adjustClock({ client_time: sentAt, server_time: serverTime }) {
    const delay = Date.now() - sentAt;
    // The quickest exchange gives the most precise measure.
    if (delay > this.bestDelay) return;
    this.bestDelay = delay;
    this.clockOffset = serverTime + delay / 2 - Date.now();
  }

  beat() {
    if (this.retry || this.stopped) return;
    if (Date.now() - this.lastHeard > SILENCE_LIMIT) {
      // The network vanished without closing the connection.
      this.replace();
      return;
    }
    this.send("ping", { client_time: Date.now() });
  }

  replace() {
    const silent = this.socket;
    this.closed(0);
    silent.close();
  }

  closed(code) {
    if (this.retry || this.stopped) return;
    if (isFinal(code)) {
      this.stopped = true;
      this.onStatus("stopped");
      return;
    }
    this.onStatus("reconnecting");
    const delay = RETRY_DELAYS[Math.min(this.attempt, RETRY_DELAYS.length - 1)];
    this.attempt += 1;
    // The random part keeps a whole class from returning at the same instant.
    this.retry = setTimeout(() => {
      this.retry = null;
      this.open();
    }, delay * (0.8 + Math.random() * 0.4));
  }
}
