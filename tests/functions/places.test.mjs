import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Towns with no health center (McAllen, TX; Ely, NV) come from data/places/<letter>.json (Census places).
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};
const names = ["normPlace", "matchCity", "editDistance", "typoCities", "placeLabel", "placesFor", "placeIndex"];
const helpers = () => names.filter((n) => src.includes(`function ${n}(`)).map(grab).join("");
const FILES = {
  "cities.json": { "Malden, MA": [42.4, -71.1], "Millen, GA": [32.8, -81.9], "Ely, MN": [47.9, -91.9], "Mission, TX": [26.2, -98.3] },
  "places/m.json": { "McAllen, TX": [26.225, -98.2461] },
  "places/e.json": { "Ely, NV": [39.2649, -114.8709], "Ely, IA": [41.87, -91.58] },
};
const loadGeocode = () => new Function("files",
  `let cities = null; const getJSON = async (p) => files[p] ?? null; ${helpers()}${grab("geocode")}; return geocode;`)(FILES);

test("a_town_with_no_health_center_is_found_from_the_census_places", async () => {
  const geocode = loadGeocode();
  assert.deepEqual(await geocode("McAllen"), { lat: 26.225, lon: -98.2461, label: "McAllen, TX" });
  assert.equal((await geocode("mcallen, tx")).label, "McAllen, TX");
  assert.equal((await geocode("Mission")).label, "Mission, TX"); // health-center cities still work
});

test("a_name_in_several_states_asks_across_centers_and_places", async () => {
  const geocode = loadGeocode();
  assert.deepEqual(await geocode("Ely"), { choices: ["Ely, IA", "Ely, MN", "Ely, NV"] });
  assert.equal((await geocode("Ely, NV")).label, "Ely, NV");
});

test("typos_still_suggest_when_nothing_matches", async () => {
  const geocode = loadGeocode();
  assert.equal((await geocode("McAlen")).choices[0], "McAllen, TX"); // closest first
});
