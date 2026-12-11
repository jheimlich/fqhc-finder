import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// app.js is a browser script, not a module: load just the functions under test from it.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const css = readFileSync(new URL("../../public/styles.css", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};

// A tiny stand-in for the page: elements keyed by selector.
function fakePage(href) {
  const el = () => ({
    hidden: false, textContent: "old", children: ["x"], scrolled: null,
    replaceChildren(...c) { this.children = c; },
    scrollIntoView(o) { this.scrolled = o; },
  });
  const els = { ".results-head": el(), "#results-heading": el(), "#list": el(), "#more": el(), "#status": el(), "#map": el() };
  const page = { els, href, layerRemoved: false };
  page.$ = (s) => els[s];
  page.location = { get href() { return page.href; } };
  page.history = { replaceState: (_a, _b, u) => { page.href = String(u); } };
  return page;
}

test("hidden_attribute_beats_display_rules", () => {
  assert.match(css.replace(/\s+/g, ""), /\[hidden\]\{display:none!important;?\}/);
});

test("set_param_sets_and_deletes", () => {
  const setParam = new Function(`${grab("setParam")}; return setParam;`)();
  assert.equal(setParam("https://x.org/?q=37203&r=25", "q", null), "https://x.org/?r=25");
  assert.equal(setParam("https://x.org/?q=37203&r=25", "r", "50"), "https://x.org/?q=37203&r=50");
  assert.equal(setParam("https://x.org/", "q", "Nashville, TN"), "https://x.org/?q=Nashville%2C+TN");
});

test("failed_search_clears_old_results_and_url", () => {
  const page = fakePage("https://x.org/?q=37203&r=25");
  const state = { results: [1, 2], all: [1, 2], origin: { label: "37203" }, shown: 40 };
  const clearResults = new Function("$", "state", "location", "history", "PAGE", "layer",
    `${grab("setParam")}${grab("clearResultsView")}${grab("clearResults")}; return clearResults;`)(
    page.$, state, page.location, page.history, 20, { remove() { page.layerRemoved = true; } });
  clearResults();
  assert.equal(state.results, null);
  assert.equal(state.all, null);
  assert.equal(state.origin, null);
  assert.equal(state.shown, 20);
  assert.equal(page.els[".results-head"].hidden, true);
  assert.equal(page.els["#results-heading"].textContent, "");
  assert.deepEqual(page.els["#list"].children, []);
  assert.equal(page.els["#more"].hidden, true);
  assert.equal(page.els["#map"].hidden, true);
  assert.equal(page.layerRemoved, true);
  assert.equal(page.href, "https://x.org/?r=25");
});

test("not_found_and_zero_results_use_the_clearing_helpers", () => {
  assert.match(grab("searchText"), /if \(!origin\) \{[\s\S]*clearResults\(\);[\s\S]*setStatus\(t\("notFound"\), true\)/);
  assert.match(grab("render"), /if \(!results\.length\) \{\s*clearResultsView\(\);/);
});

test("failure_messages_scroll_into_view_in_a_live_region", () => {
  const html = readFileSync(new URL("../../public/index.html", import.meta.url), "utf8");
  assert.match(html, /<p id="status" class="status" role="status"[^>]*>/);
  const page = fakePage("https://x.org/");
  const revealStatus = new Function("$", `${grab("revealStatus")}; return revealStatus;`)(page.$);
  revealStatus();
  assert.deepEqual(page.els["#status"].scrolled, { block: "nearest" });
  assert.match(grab("searchText"), /setStatus\(t\("notFound"\), true\);\s*revealStatus\(\);/);
  assert.match(grab("render"), /setStatus\(t\("none", state\.radius\)\);\s*if \(focus\) revealStatus\(\);/);
});

test("radius_change_is_saved_in_the_url", () => {
  const handler = src.match(/\$\("#radius"\)\.addEventListener\("change", \(\) => \{[^\n]*\n/);
  assert.ok(handler, "radius change handler not found");
  assert.match(handler[0], /history\.replaceState\(null, "", setParam\(location\.href, "r", \$\("#radius"\)\.value\)\)/);
  assert.match(handler[0], /if \(state\.origin\) run\(state\.origin\)/);
});

test("show_more_never_brings_back_cleared_results", () => {
  assert.match(src, /\$\("#more"\)\.addEventListener\("click", \(\) => \{ if \(!state\.results\) return;/);
});
