import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// The walkthrough found a domestic-violence shelter clinic (4 hrs/week, residents only) ranked first with a plain
// badge. Shelter sites and sites open under 20 hours a week now carry a warning badge and rank as if 5 miles farther.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};
const consts = src.match(/const LIMITED_HOURS = \d+, LIMITED_PENALTY_MI = \d+;/);
const load = () => new Function(`${consts?.[0] ?? ""} ${grab("isLimited")} ${grab("rankSites")} return { isLimited, rankSites };`)();

test("limited_means_a_shelter_or_under_20_hours_a_week", () => {
  assert.ok(consts, "LIMITED_HOURS / LIMITED_PENALTY_MI constants missing");
  const { isLimited } = load();
  assert.equal(isLimited({ f: ["shelter"], h: 40 }), true);
  assert.equal(isLimited({ h: 4 }), true);
  assert.equal(isLimited({ h: 19 }), true);
  assert.equal(isLimited({ h: 20 }), false);
  assert.equal(isLimited({}), false, "unknown hours are not treated as limited");
  assert.equal(isLimited({ f: ["school"], h: 40 }), false, "school sites have their own toggle");
});

test("limited_sites_rank_as_if_five_miles_farther_but_keep_their_distance", () => {
  const { rankSites } = load();
  const sites = [
    { n: "Shelter", d: 1, f: ["shelter"], h: 4 },
    { n: "Clinic", d: 3, h: 40 },
    { n: "Far clinic", d: 7, h: 40 },
    { n: "Part-time", d: 4, h: 8 },
  ];
  const got = rankSites(sites);
  assert.deepEqual(got.map((s) => s.n), ["Clinic", "Shelter", "Far clinic", "Part-time"]);
  assert.equal(got[1].d, 1, "the shown distance is unchanged");
  assert.deepEqual(sites.map((s) => s.n), ["Shelter", "Clinic", "Far clinic", "Part-time"], "input not mutated");
});

test("search_results_use_the_ranking", () => {
  assert.match(grab("filter"), /state\.results = rankSites\(/);
});

test("cards_warn_on_shelters_and_few_hours", () => {
  const c = grab("card");
  assert.match(c, /f === "shelter"/);
  assert.match(c, /isLimited\(s\)/);
  assert.match(src, /b_shelter: "At a shelter — usually for residents only"/);
  assert.match(src, /b_shelter: "En un refugio — normalmente solo para residentes"/);
  assert.match(src, /b_hoursFew: \(h\) => `Open only \$\{h\} hrs\/week — call first`/);
  assert.match(src, /b_hoursFew: \(h\) => `Abierto solo \$\{h\} h\/semana — llame antes`/);
});
