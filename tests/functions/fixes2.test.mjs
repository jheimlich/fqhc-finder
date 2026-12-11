import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};

test("map_shows_only_in_map_view_with_results", () => {
  const mapShown = new Function(`${grab("mapShown")}; return mapShown;`)();
  assert.equal(mapShown("map", [{}]), true);
  assert.equal(mapShown("map", []), false);
  assert.equal(mapShown("map", null), false);
  assert.equal(mapShown("list", [{}]), false);
});

test("emptying_results_hides_the_map", () => {
  assert.match(grab("clearResultsView"), /\$\("#map"\)\.hidden = true/);
  assert.match(grab("setView"), /\$\("#map"\)\.hidden = !mapShown\(v, state\.results\)/);
  assert.match(grab("render"), /\$\("#map"\)\.hidden = !mapShown\(state\.view, results\)/);
});

test("source_link_is_capitalized_like_the_center_page", () => {
  assert.match(src, /source: "Source", stale: "may be out of date"/);
  assert.match(src, /source: "Fuente", stale: "puede estar desactualizada"/);
});
