import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const html = readFileSync(new URL("../../public/index.html", import.meta.url), "utf8");
const css = readFileSync(new URL("../../public/styles.css", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};

test("map_is_the_default_view_unless_hidden_this_session", () => {
  const initialView = new Function(`${grab("initialView")}; return initialView;`)();
  assert.equal(initialView(null), "map");
  assert.equal(initialView("map"), "map");
  assert.equal(initialView("list"), "list");
  assert.equal(initialView("junk"), "map");
  assert.match(src, /view: initialView\(sessionStorage\.getItem\("view"\)\)/);
});

test("hiding_the_map_is_remembered_for_the_session", () => {
  assert.match(grab("setView"), /sessionStorage\.setItem\("view", v\)/);
});

test("toggle_starts_with_map_pressed", () => {
  assert.match(html, /id="view-list" aria-pressed="false"/);
  assert.match(html, /id="view-map" aria-pressed="true"/);
});

test("map_bounds_cover_the_search_radius", () => {
  const mapBounds = new Function(`${grab("mapBounds")}; return mapBounds;`)();
  const o = { lat: 36, lon: -86.8 };
  const [[s, w], [n, e]] = mapBounds(o, 25, []);
  assert.ok(Math.abs(n - 36 - 25 / 69) < 1e-9 && Math.abs(36 - s - 25 / 69) < 1e-9);
  assert.ok(e > -86.8 + 25 / 69 && w < -86.8 - 25 / 69); // longitude degrees are shorter away from the equator
  const [[s10], [n10]] = mapBounds(o, 10, []);
  assert.ok(n10 - s10 < n - s, "a smaller radius gives a tighter map");
});

test("map_bounds_also_cover_results_outside_the_circle", () => {
  const mapBounds = new Function(`${grab("mapBounds")}; return mapBounds;`)();
  const [[s, w], [n, e]] = mapBounds({ lat: 36, lon: -86.8 }, 5, [[37, -85]]);
  assert.ok(n >= 37 && e >= -85);
  assert.ok(s < 36 && w < -86.8);
});

test("map_draws_the_radius_and_fits_to_it", () => {
  const body = grab("updateMap");
  assert.match(body, /L\.circle\(\[state\.origin\.lat, state\.origin\.lon\], \{ radius: state\.radius \* 1609\.34/);
  assert.match(body, /fitBounds\(mapBounds\(state\.origin, state\.radius, pts\)/);
});

test("no_results_never_draws_a_map", () => {
  assert.match(grab("updateMap"), /!state\.results\?\.length\) return/);
});

test("map_is_shorter_on_phones", () => {
  assert.match(css, /@media \(max-width: 600px\) \{\s*\.map \{ height: min\(40vh, 300px\); \}/);
});

test("toggle_matches_a_remembered_choice_on_load", () => {
  assert.match(grab("init"), /setView\(state\.view\)/);
});
