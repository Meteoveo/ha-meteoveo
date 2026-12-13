// The card's definition against Home Assistant's REAL registry polyfill, in a real browser
// (ADR-1214).
//
// Home Assistant's app.js bundles @webcomponents/scoped-custom-element-registry, which
// replaces `window.customElements` with a new, empty registry. The card is an extra module
// loaded in parallel with app.js; on a cold cache it ran first and defined itself in the
// native registry only, and every dashboard said "Custom element doesn't exist:
// meteoveo-card" (47 of 48 cold loads on the lab Home Assistant, 2026-12-13). This script
// plays the three orders out in Chromium with the polyfill itself:
//
//   cold   - the card, then the polyfill, then Home Assistant's root element
//   warm   - the polyfill, then the card, then the root element
//   no-ha  - the card alone (the preview harness, any page without Home Assistant)
//
// Neither Playwright nor the polyfill is a dependency of this repository, so both are borrowed:
//
//   REGISTRY_POLYFILL_JS=/path/to/scoped-custom-element-registry.min.js \
//   PLAYWRIGHT_FROM=/path/to/a/project/with/playwright \
//   node tools/card-preview/registry.check.mjs
//
// The polyfill file is the one the npm package @webcomponents/scoped-custom-element-registry
// ships (checked with 0.0.11). Exit code 0 means every check passed.

import { createServer } from "node:http";
import { readFileSync, statSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const from = process.env.PLAYWRIGHT_FROM;
if (!from) throw new Error("Set PLAYWRIGHT_FROM to a project that has Playwright installed.");
const POLYFILL = process.env.REGISTRY_POLYFILL_JS && path.resolve(process.env.REGISTRY_POLYFILL_JS);
if (!POLYFILL || !statSync(POLYFILL, { throwIfNoEntry: false })) {
  throw new Error("Set REGISTRY_POLYFILL_JS to scoped-custom-element-registry.min.js (npm @webcomponents/scoped-custom-element-registry).");
}
const { chromium } = createRequire(path.join(path.resolve(from), "package.json"))("playwright");

const CARD = "/custom_components/meteoveo/frontend/meteoveo-card.js";
// One page per order. Each step waits for the one before, so the order is the one named.
const steps = {
  card: `await import("${CARD}");`,
  polyfill: `await new Promise((ok, fail) => { const s = document.createElement("script"); s.src = "/polyfill.js"; s.onload = ok; s.onerror = fail; document.head.append(s); });`,
  // What Home Assistant does once its registry is in place: a dashboard asks for the card
  // (and, as its error card does, waits for it), then the root element is defined.
  ha: `window.__waited = customElements.whenDefined("meteoveo-card").then(() => true);
       customElements.define("home-assistant", class extends HTMLElement {});`,
};
const orders = {
  cold: ["card", "polyfill", "ha"],
  warm: ["polyfill", "card", "ha"],
  "no-ha": ["card"],
};
const pageFor = (order) => `<!DOCTYPE html><html><body><script type="module">
${orders[order].map((s) => steps[s]).join("\n")}
await new Promise((ok) => setTimeout(ok, 50));
const Card = customElements.get("meteoveo-card");
let built = null;
if (Card) {
  const el = document.createElement("meteoveo-card");
  el.setConfig({ entity: "weather.x" });
  document.body.append(el);
  built = { isCard: el instanceof Card, hasShadow: !!el.shadowRoot, hasHaCard: !!el.shadowRoot.querySelector("ha-card") };
}
window.__result = {
  defined: !!Card,
  waited: window.__waited ? await Promise.race([window.__waited, new Promise((ok) => setTimeout(() => ok(false), 500))]) : null,
  built,
  listed: (window.customCards || []).filter((c) => c.type === "meteoveo-card").length,
};
</script></body></html>`;

const TYPES = { ".js": "text/javascript", ".mjs": "text/javascript", ".html": "text/html" };
const server = createServer((req, res) => {
  const url = new URL(req.url, "http://localhost");
  if (url.pathname === "/page.html") {
    res.writeHead(200, { "content-type": "text/html" }).end(pageFor(url.searchParams.get("order")));
    return;
  }
  const file = url.pathname === "/polyfill.js" ? POLYFILL : path.join(REPO, decodeURIComponent(url.pathname));
  if (file !== POLYFILL && !file.startsWith(REPO + path.sep)) { res.writeHead(403).end(); return; }
  try {
    res.writeHead(200, { "content-type": TYPES[path.extname(file)] || "application/octet-stream" }).end(readFileSync(file));
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
const base = `http://127.0.0.1:${server.address().port}`;

const browser = await chromium.launch();
let failed = 0;
const check = (name, actual, expected) => {
  const ok = actual === expected;
  if (!ok) failed += 1;
  console.log(`${ok ? "ok  " : "FAIL"}  ${name}: ${JSON.stringify(actual)}${ok ? "" : ` (expected ${JSON.stringify(expected)})`}`);
};
try {
  for (const order of Object.keys(orders)) {
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e && e.message)));
    await page.goto(`${base}/page.html?order=${order}`);
    await page.waitForFunction(() => window.__result !== undefined, null, { timeout: 10000 }).catch(() => {});
    const r = await page.evaluate(() => window.__result ?? null);
    console.log(`${order} (${orders[order].join(" -> ")}):`);
    check("  defined in the registry the page uses", r?.defined, true);
    if (orders[order].includes("ha")) check("  a card that waited for the element gets it", r?.waited, true);
    check("  a created card is the card, with its shadow root and ha-card",
      r?.built ? r.built.isCard && r.built.hasShadow && r.built.hasHaCard : null, true);
    check("  listed once in the card picker", r?.listed, 1);
    check("  no errors in the page", errors.join(" | "), "");
    await page.close();
  }
} finally {
  await browser.close();
  server.close();
}
console.log(failed ? `\n${failed} check(s) failed.` : "\nAll checks passed.");
process.exit(failed ? 1 : 0);
