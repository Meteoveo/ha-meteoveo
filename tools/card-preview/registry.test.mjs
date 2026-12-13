// The card's definition must reach the registry Home Assistant looks in (ADR-1214):
// `node --test tools/card-preview/registry.test.mjs`.
//
// Home Assistant's frontend bundles a scoped custom-element registry polyfill that
// replaces `window.customElements` with a new, empty registry when app.js runs. The card
// is loaded as an extra module in parallel; on a cold cache it runs first and defines
// itself in the native registry, which the new one does not know: the dashboard then
// says "Custom element doesn't exist: meteoveo-card" (47 of 48 cold loads on the lab
// Home Assistant, 2026-12-13). These stand-in registries play that order out in Node;
// the real polyfill in a real browser is checked by registry.check.mjs.
import { test } from "node:test";
import assert from "node:assert/strict";

class Registry {
  constructor() {
    this.defs = new Map();
    this.waiting = new Map();
  }
  define(name, cls) {
    if (this.defs.has(name)) throw new Error(`${name} has already been used with this registry`);
    this.defs.set(name, cls);
    (this.waiting.get(name) || []).forEach((resolve) => resolve(cls));
    this.waiting.delete(name);
  }
  get(name) {
    return this.defs.get(name);
  }
  whenDefined(name) {
    if (this.defs.has(name)) return Promise.resolve(this.defs.get(name));
    return new Promise((resolve) => this.waiting.set(name, [...(this.waiting.get(name) || []), resolve]));
  }
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

test("loaded before Home Assistant's registry replaces the native one, the card is in the new one too", async () => {
  const native = new Registry();
  globalThis.window = globalThis;
  globalThis.HTMLElement = class {};
  globalThis.customElements = native;
  const info = console.info;
  console.info = () => {};
  try {
    await import("../../custom_components/meteoveo/frontend/meteoveo-card.js?cold-load");
  } finally {
    console.info = info;
  }
  const Card = native.get("meteoveo-card");
  assert.ok(Card, "defined in the registry that was there when it loaded");

  // app.js: the polyfill puts a new, empty registry in place ...
  const scoped = new Registry();
  globalThis.customElements = scoped;
  // ... a dashboard card asks for the element and waits for it, as Home Assistant's error card does ...
  const arrived = scoped.whenDefined("meteoveo-card");
  // ... and then Home Assistant defines its root element (the polyfill also defines it natively).
  native.define("home-assistant", class {});
  scoped.define("home-assistant", class {});
  await tick();

  assert.equal(scoped.get("meteoveo-card"), Card, "the same card class, in the registry Home Assistant looks in");
  assert.equal(await arrived, Card, "a card that waited for the element is rebuilt");
  assert.equal(globalThis.customCards.filter((c) => c.type === "meteoveo-card").length, 1, "listed once in the card picker");
});

test("two copies loaded around the registry swap are listed once in the card picker", async () => {
  // The card can arrive twice under two URLs (the integration's `?v=` address and a
  // hand-added extra_module_url): one copy before the polyfill, one after it but before
  // Home Assistant's root element. Each lands in a different registry; the picker must
  // still list the card once - the decision comes from the shared list, not the copy.
  const native = new Registry();
  globalThis.window = globalThis;
  globalThis.HTMLElement = class {};
  globalThis.customElements = native;
  delete globalThis.customCards;
  const info = console.info;
  console.info = () => {};
  try {
    await import("../../custom_components/meteoveo/frontend/meteoveo-card.js?copy-a");
    const scoped = new Registry();
    globalThis.customElements = scoped;
    await import("../../custom_components/meteoveo/frontend/meteoveo-card.js?copy-b");
    native.define("home-assistant", class {});
    scoped.define("home-assistant", class {});
    await tick();
    assert.ok(scoped.get("meteoveo-card"), "defined in the registry Home Assistant looks in");
  } finally {
    console.info = info;
  }
  assert.equal(globalThis.customCards.filter((c) => c.type === "meteoveo-card").length, 1, "listed once in the card picker");
});
