// Host reads, cached for one render. Every read of Herdr's live lists (panes(),
// spaces(), terminals()...) copies the whole list into JS. Drawing the sidebar
// asked for them ~130 times per frame, and on busy setups that pushed renders
// past the host's time limit ("This view could not be re-rendered", interrupted).
// Herdr's own agents mod fixed the same thing (#485) by reading each snapshot once.
// Outside `duringRender` (timers, clicks) every call reads live, as before.
import * as herdr from "herdr";

// The cache must never outlive its render. A render the host interrupts (its time
// limit) ends with an exception nothing can catch, so `finally` may never run:
// every render therefore starts a fresh cache, and a leftover one expires.
const MEMO_MAX_AGE_MS = 1000;
let memo = null;
let memoAt = 0;

// Runs `fn` (one copy's whole render) with one snapshot per host read.
export function duringRender(fn) {
  memo = new Map();
  memoAt = Date.now();
  try {
    return fn();
  } finally {
    memo = null;
  }
}

function cached(key, read) {
  if (memo && Date.now() - memoAt > MEMO_MAX_AGE_MS) memo = null;
  if (!memo) return read();
  if (!memo.has(key)) memo.set(key, read());
  return memo.get(key);
}

export const spaces = () => cached("spaces", herdr.spaces);
export const panes = () => cached("panes", herdr.panes);
export const machines = () => cached("machines", herdr.machines);
export const terminals = () => cached("terminals", herdr.terminals);
export const agents = () => cached("agents", herdr.agents);
export const focused = () => cached("focused", herdr.focused);
export const layout = () => cached("layout", herdr.layout);
export const theme = () => cached("theme", herdr.theme);
export const window = () => cached("window", herdr.window);
export const shared = (key) => cached(`shared:${key}`, () => herdr.shared(key));

// A write drops the cached value, so the rest of this render reads it fresh.
export function setShared(key, value) {
  memo?.delete(`shared:${key}`);
  return herdr.setShared(key, value);
}
