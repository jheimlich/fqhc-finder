import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Rural searches (Ely, NV) found nothing within 50 miles and told people to "try a larger distance" that doesn't
// exist. Now the nearest centers are shown, however far, with a note.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};

const sites = [{ n: "A", d: 80 }, { n: "B", d: 120 }, { n: "C", d: 140 }, { n: "D", d: 300 }];
const load = (calls) => new Function("calls", "sites",
  `const sitesNear = async (lat, lon, r) => { calls.push(r); return sites.filter((s) => s.d <= r); }; ${grab("nearestSites")}; return nearestSites;`)(calls, sites);

test("nearest_sites_widen_until_three_are_found", async () => {
  const calls = [];
  const got = await load(calls)(1, 2);
  assert.deepEqual(got.map((s) => s.n), ["A", "B", "C"]);
  assert.deepEqual(calls, [100, 250]);
});

test("nearest_sites_returns_what_it_has_at_the_widest_ring", async () => {
  const calls = [];
  const few = new Function("calls",
    `const sitesNear = async (lat, lon, r) => { calls.push(r); return r >= 500 ? [{ n: "Far", d: 480 }] : []; }; ${grab("nearestSites")}; return nearestSites;`)(calls);
  assert.deepEqual((await few(1, 2)).map((s) => s.n), ["Far"]);
  assert.deepEqual(calls, [100, 250, 500]);
});

test("no_results_shows_the_nearest_instead_of_a_dead_end", () => {
  assert.match(grab("run"), /if \(!all\.length\) \{[\s\S]*nearestSites\(origin\.lat, origin\.lon\)/);
  assert.doesNotMatch(src, /Try a larger distance/);
  assert.doesNotMatch(src, /Pruebe una distancia mayor/);
  assert.match(src, /nearestNote: \(r\) => `No health centers within \$\{r\} miles\. These are the closest/);
});
