// The card's styling hooks, checked in a real browser against the REAL card-mod.
//
// A dashboard user restyles cards in two ways: with card-mod (a `card_mod:` key in
// the card's YAML), or with the card's own CSS variables and `::part` names, which
// also work from a theme. Both must survive the card's re-renders - the card
// redraws whenever the weather changes, and card-mod adds its style only once.
// None of this can be seen without a browser, so this script loads the preview
// harness in Chromium, loads card-mod as Home Assistant would, puts one card in a
// stand-in for Home Assistant's `hui-card` wrapper (how every dashboard card is
// created) and one straight in the page (the `ha-card` path card-mod also hooks),
// re-renders them, and reads the computed styles.
//
// Neither Playwright nor card-mod is a dependency of this repository, so both are
// borrowed:
//
//   CARD_MOD_JS=/path/to/card-mod.js \
//   PLAYWRIGHT_FROM=/path/to/a/project/with/playwright \
//   node tools/card-preview/styling.check.mjs
//
// With SCREENSHOT=<dir> it also saves the documented recipe next to an unstyled card.
//
// `card-mod.js` is the file card-mod's own repository ships at a release tag
// (checked with 4.2.1). Exit code 0 means every check passed.

import { createServer } from "node:http";
import { readFileSync, statSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const from = process.env.PLAYWRIGHT_FROM;
if (!from) throw new Error("Set PLAYWRIGHT_FROM to a project that has Playwright installed.");
const CARD_MOD = process.env.CARD_MOD_JS && path.resolve(process.env.CARD_MOD_JS);
if (!CARD_MOD || !statSync(CARD_MOD, { throwIfNoEntry: false })) {
  throw new Error("Set CARD_MOD_JS to card-mod's card-mod.js (from its repository, at a release tag).");
}
const { chromium } = createRequire(path.join(path.resolve(from), "package.json"))("playwright");

const TYPES = { ".js": "text/javascript", ".mjs": "text/javascript", ".html": "text/html", ".json": "application/json" };
const server = createServer((req, res) => {
  const route = decodeURIComponent(new URL(req.url, "http://localhost").pathname);
  const file = route === "/card-mod.js" ? CARD_MOD : path.join(REPO, route);
  if (file !== CARD_MOD && !file.startsWith(REPO + path.sep)) { res.writeHead(403).end(); return; }
  try {
    const body = readFileSync(file);
    res.writeHead(200, { "content-type": TYPES[path.extname(file)] || "application/octet-stream" }).end(body);
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
const base = `http://127.0.0.1:${server.address().port}`;

const browser = await chromium.launch();
const page = await browser.newPage();
const pageErrors = [];
page.on("pageerror", (e) => pageErrors.push(String(e && e.message)));

let failed = 0;
const check = (name, actual, expected) => {
  const ok = actual === expected;
  if (!ok) failed += 1;
  console.log(`${ok ? "ok  " : "FAIL"}  ${name}: ${JSON.stringify(actual)}${ok ? "" : ` (expected ${JSON.stringify(expected)})`}`);
};

try {
  await page.goto(`${base}/tools/card-preview/index.html`);
  await page.waitForFunction(() => document.querySelectorAll("meteoveo-card").length > 0);

  // Home Assistant creates every dashboard card inside a `hui-card` and calls its
  // `_loadElement`; card-mod 4 hooks exactly that method. This stand-in does what
  // the real one does with the card element, and nothing else.
  await page.evaluate(() => {
    // card-mod renders no style until Home Assistant's root element has a `hass`
    // with a theme selected (it merges theme styles in first).
    class HomeAssistant extends HTMLElement {}
    customElements.define("home-assistant", HomeAssistant);
    const root = document.createElement("home-assistant");
    root.hass = {
      themes: { themes: {}, theme: "default", darkMode: false },
      connection: { subscribeEvents: () => Promise.resolve(() => {}) },
    };
    document.body.append(root);
    class HuiCard extends HTMLElement {
      _loadElement() {
        const el = document.createElement("meteoveo-card");
        el.setConfig(this.config);
        el.hass = this.hass;
        this._element = el;
        this.append(el);
      }
    }
    customElements.define("hui-card", HuiCard);
  });
  await page.addScriptTag({ url: "/card-mod.js", type: "module" });
  await page.waitForFunction(() => !!customElements.get("card-mod"));

  const DOCUMENTED_RECIPE = `:host {
  --meteoveo-name-font-size: 22px;
  --meteoveo-name-font-weight: 700;
  --meteoveo-temperature-font-weight: 600;
  --meteoveo-probability-color: rgb(255, 255, 255);
  --meteoveo-probability-background: rgb(47, 146, 198);
  --meteoveo-probability-padding-inline: 7px;
  --meteoveo-probability-padding-block: 2px;
}`;

  await page.evaluate(({ recipe }) => {
    const first = document.querySelector("meteoveo-card");
    const hass = first._hass;
    const entity = first._config.entity;
    const area = document.createElement("div");
    area.id = "styling-check";
    area.style.width = "420px";
    document.body.prepend(area);

    // 1. In a hui-card, with a plain card-mod rule on a class.
    const a = document.createElement("hui-card");
    a.id = "cardmod-class";
    a.config = { type: "custom:meteoveo-card", entity, card_mod: { style: ".temp { font-weight: 600; }" } };
    a.hass = hass;
    // 2. In a hui-card, with the documented recipe (the card's own variables).
    const b = document.createElement("hui-card");
    b.id = "cardmod-variables";
    b.config = { type: "custom:meteoveo-card", entity, card_mod: { style: recipe } };
    b.hass = hass;
    area.append(a, b);
    a._loadElement();
    b._loadElement();

    // 3. Straight in the page (card-mod's ha-card path), with a class rule.
    const c = document.createElement("meteoveo-card");
    c.id = "hacard-class";
    c.setConfig({ entity, card_mod: { style: ".place { font-size: 22px; }" } });
    area.append(c);
    c.hass = hass;

    // 4. Variables set from outside, as a theme would.
    const d = document.createElement("meteoveo-card");
    d.id = "theme-variables";
    d.setConfig({ entity });
    d.style.cssText = "--meteoveo-temperature-font-weight: 600; --meteoveo-name-font-size: 22px;"
      + " --meteoveo-probability-color: rgb(255, 255, 255); --meteoveo-probability-background: rgb(47, 146, 198);"
      + " --meteoveo-probability-padding-inline: 7px; --meteoveo-probability-padding-block: 2px;";
    area.append(d);
    d.hass = hass;

    // 5. ::part from the page.
    const e = document.createElement("meteoveo-card");
    e.id = "parts";
    e.setConfig({ entity });
    const style = document.createElement("style");
    style.textContent = `#parts::part(name) { font-size: 21px; } #parts::part(temperature) { font-weight: 700; }
      #parts::part(daily-probability) { background: rgb(1, 2, 3); } #parts::part(hourly-probability) { color: rgb(4, 5, 6); }
      #parts::part(probability) { padding: 2px 7px; }`;
    area.append(style, e);
    e.hass = hass;

    // 6. ::part from the card's own card-mod, the form docs/card.md gives for a dashboard.
    const f = document.createElement("hui-card");
    f.id = "cardmod-part";
    f.config = { type: "custom:meteoveo-card", entity, card_mod: { style: ":host::part(temperature) { font-weight: 800; }" } };
    f.hass = hass;
    area.append(f);
    f._loadElement();

    // 7. Side paddings that are not one length (a theme writes a bare 0; a missing unit;
    //    two values) must not take the daily list apart.
    for (const [i, value] of ["0", "7", "4px 8px"].entries()) {
      const g = document.createElement("meteoveo-card");
      g.id = `bad-padding-${i}`;
      g.setConfig({ entity });
      g.style.cssText = `--meteoveo-probability-background: rgb(47, 146, 198); --meteoveo-probability-padding-inline: ${value};`;
      area.append(g);
      g.hass = hass;
    }
  }, { recipe: DOCUMENTED_RECIPE });

  // card-mod adds its style a tick after the card is loaded; then the card redraws,
  // as it does whenever the weather changes.
  await page.waitForTimeout(300);
  await page.evaluate(async () => {
    const cards = [...document.querySelectorAll("#styling-check meteoveo-card")];
    for (let i = 0; i < 3; i += 1) {
      for (const card of cards) card._render();
      await new Promise((ok) => setTimeout(ok, 50));
    }
  });
  await page.waitForTimeout(300);

  const read = await page.evaluate(() => {
    const card = (id) => document.querySelector(`#${id}`)?.matches("meteoveo-card")
      ? document.querySelector(`#${id}`) : document.querySelector(`#${id} meteoveo-card`);
    const css = (id, selector) => {
      const el = card(id).shadowRoot.querySelector(selector);
      if (!el) return null;
      const s = getComputedStyle(el);
      return { fontSize: s.fontSize, fontWeight: s.fontWeight, color: s.color, background: s.backgroundColor, padding: s.padding };
    };
    const wetDay = (id) => {
      const all = [...card(id).shadowRoot.querySelectorAll(".day .p")];
      const wet = all.find((p) => p.textContent.trim() !== "");
      const dry = all.find((p) => p.textContent.trim() === "");
      const s = (el) => el && { color: getComputedStyle(el).color, background: getComputedStyle(el).backgroundColor, padding: getComputedStyle(el).padding };
      // Every wet day's badge on one line, and clear of the low temperature next to it.
      const fits = all.filter((p) => p.textContent.trim() !== "").every((p) => {
        const text = document.createRange();
        text.selectNodeContents(p);
        const lo = p.parentElement.querySelector(".lo");
        return text.getClientRects().length === 1 && p.getBoundingClientRect().right <= lo.getBoundingClientRect().left;
      });
      // The rain-chance column is equally wide in every row, badge or none, so the
      // badge moves nothing (each row is its own grid).
      const tracks = new Set([...card(id).shadowRoot.querySelectorAll(".day")].map((day) => getComputedStyle(day).gridTemplateColumns.split(" ")[2]));
      return { wet: s(wet), dry: s(dry), fits, track: tracks.size === 1 ? [...tracks][0] : [...tracks].join(" / ") };
    };
    const wetHour = (id) => {
      const wet = [...card(id).shadowRoot.querySelectorAll(".hour .p")].find((p) => p.textContent.trim() !== "");
      return wet ? getComputedStyle(wet).color : null;
    };
    const plain = document.querySelector("#grid meteoveo-card"); // a harness card, untouched by any of the above
    const plainCss = (selector) => {
      const s = getComputedStyle(plain.shadowRoot.querySelector(selector));
      return { fontSize: s.fontSize, fontWeight: s.fontWeight, color: s.color, background: s.backgroundColor, padding: s.padding };
    };
    return {
      cardmodElementInHui: !!card("cardmod-class").shadowRoot.querySelector("card-mod"),
      cardmodClassTemp: css("cardmod-class", ".temp"),
      cardmodVarsPlace: css("cardmod-variables", ".place"),
      cardmodVarsTemp: css("cardmod-variables", ".temp"),
      cardmodVarsDay: wetDay("cardmod-variables"),
      hacardPlace: css("hacard-class", ".place"),
      themeTemp: css("theme-variables", ".temp"),
      themePlace: css("theme-variables", ".place"),
      themeDay: wetDay("theme-variables"),
      partsPlace: css("parts", ".place"),
      partsTemp: css("parts", ".temp"),
      partsDay: wetDay("parts"),
      partsHour: wetHour("parts"),
      partsDryHour: (() => {
        const dry = [...card("parts").shadowRoot.querySelectorAll(".hour .p")].find((p) => p.textContent.trim() === "");
        return dry ? `${getComputedStyle(dry).backgroundColor} | ${getComputedStyle(dry).padding}` : null;
      })(),
      cardmodPartTemp: css("cardmod-part", ".temp"),
      badPadding: [0, 1, 2].map((i) => {
        const r = card(`bad-padding-${i}`).shadowRoot;
        const day = r.querySelector(".day");
        const tracks = getComputedStyle(day).gridTemplateColumns.split(" ");
        return `${tracks.length} tracks, chance column ${tracks[2]}, row ${Math.round(day.getBoundingClientRect().height) < 60 ? "one line" : "broken"}`;
      }),
      plainTemp: plainCss(".temp"),
      plainPlace: plainCss(".place"),
      plainDay: wetDay2(plain),
    };
    function wetDay2(el) {
      const wet = [...el.shadowRoot.querySelectorAll(".day .p")].find((p) => p.textContent.trim() !== "");
      const s = getComputedStyle(wet);
      const track = getComputedStyle(el.shadowRoot.querySelector(".day")).gridTemplateColumns.split(" ")[2];
      return { color: s.color, background: s.backgroundColor, padding: s.padding, track };
    }
  });

  console.log("card-mod in a hui-card (how every dashboard card is created):");
  check("  the <card-mod> element is still in the card after three redraws", read.cardmodElementInHui, true);
  check("  a class rule (.temp font-weight) still applies", read.cardmodClassTemp?.fontWeight, "600");
  check("  documented recipe: name size", read.cardmodVarsPlace?.fontSize, "22px");
  check("  documented recipe: name weight", read.cardmodVarsPlace?.fontWeight, "700");
  check("  documented recipe: temperature weight", read.cardmodVarsTemp?.fontWeight, "600");
  check("  documented recipe: daily rain chance colour", read.cardmodVarsDay.wet?.color, "rgb(255, 255, 255)");
  check("  documented recipe: daily rain chance background", read.cardmodVarsDay.wet?.background, "rgb(47, 146, 198)");
  check("  documented recipe: a dry day shows no empty badge", read.cardmodVarsDay.dry?.background, "rgba(0, 0, 0, 0)");
  check("  documented recipe: every badge on one line, clear of the low temperature", read.cardmodVarsDay.fits, true);
  check("  documented recipe: the rain-chance column is 3em + 2 x 7px in every row", read.cardmodVarsDay.track, "56px");
  console.log("card-mod straight on the card (the ha-card path):");
  check("  a class rule (.place font-size) still applies", read.hacardPlace?.fontSize, "22px");
  console.log("the card's CSS variables, set from outside (as a theme does):");
  check("  temperature weight", read.themeTemp?.fontWeight, "600");
  check("  name size", read.themePlace?.fontSize, "22px");
  check("  daily rain chance colour", read.themeDay.wet?.color, "rgb(255, 255, 255)");
  check("  daily rain chance background", read.themeDay.wet?.background, "rgb(47, 146, 198)");
  check("  daily rain chance padding", read.themeDay.wet?.padding, "2px 7px");
  check("  a dry day shows no empty badge", read.themeDay.dry?.background, "rgba(0, 0, 0, 0)");
  check("  every badge on one line, clear of the low temperature", read.themeDay.fits, true);
  console.log("::part from the page:");
  check("  ::part(name)", read.partsPlace?.fontSize, "21px");
  check("  ::part(temperature)", read.partsTemp?.fontWeight, "700");
  check("  ::part(daily-probability)", read.partsDay.wet?.background, "rgb(1, 2, 3)");
  check("  ::part(hourly-probability)", read.partsHour, "rgb(4, 5, 6)");
  check("  a dry day keeps no part-styled badge", `${read.partsDay.dry?.background} | ${read.partsDay.dry?.padding}`, "rgba(0, 0, 0, 0) | 0px");
  check("  a dry hour keeps no part-styled badge", read.partsDryHour, "rgba(0, 0, 0, 0) | 0px");
  console.log("::part from the card's own card-mod (the documented dashboard form):");
  check("  :host::part(temperature)", read.cardmodPartTemp?.fontWeight, "800");
  console.log("side paddings that are not one length leave the daily list intact:");
  for (const [i, value] of ["0", "7", "4px 8px"].entries()) {
    check(`  --meteoveo-probability-padding-inline: ${value}`, read.badPadding[i], "6 tracks, chance column 42px, row one line");
  }
  console.log("an unstyled card looks exactly as before:");
  check("  temperature 44px / 300", `${read.plainTemp.fontSize} / ${read.plainTemp.fontWeight}`, "44px / 300");
  check("  name 15px / 600", `${read.plainPlace.fontSize} / ${read.plainPlace.fontWeight}`, "15px / 600");
  check("  daily rain chance: blue text, no background, no padding",
    `${read.plainDay.color} | ${read.plainDay.background} | ${read.plainDay.padding}`,
    "rgb(47, 146, 198) | rgba(0, 0, 0, 0) | 0px");
  check("  the daily rain-chance column is 3em (42px), as before", read.plainDay.track, "42px");
  check("no errors in the page", pageErrors.join(" | "), "");
  // SCREENSHOT=<dir>: the documented recipe next to an unstyled card, for a review.
  if (process.env.SCREENSHOT) {
    const dir = path.resolve(process.env.SCREENSHOT);
    await page.locator("#grid meteoveo-card").first().screenshot({ path: path.join(dir, "styling-default.png") });
    await page.locator("#cardmod-variables").screenshot({ path: path.join(dir, "styling-recipe.png") });
    console.log(`screenshots in ${dir}`);
  }
} finally {
  await browser.close();
  server.close();
}

console.log(failed ? `\n${failed} check(s) failed.` : "\nAll checks passed.");
process.exit(failed ? 1 : 0);
