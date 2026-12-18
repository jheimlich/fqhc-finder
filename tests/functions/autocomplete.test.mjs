import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// app.js is a browser script, not a module: load just the functions under test from it.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};
const fns = (...names) => names.map(grab).join("");

const KEYS = ["Canon, GA", "Cañon City, CO", "Kolonia, FM", "Memphis, TN", "Nashua, NH", "Nashville, TN",
  "North Nashville, TN", "Peñuelas, PR", "Springfield, IL", "Springfield, MA", "Springfield, MO", "Springdale, AR",
  "Springer, NM", "Springhill, LA", "Springville, UT", "Springtown, TX", "Spring, TX", "Spring Lake, MI",
  "Spring Hill, FL", "Spring Valley, NY", "Springboro, OH", "Austin, TX", "Boston, MA"].sort();

const citySuggest = new Function(`${fns("normPlace", "citySuggest")}; return citySuggest;`)();

test("suggest_needs_two_letters_and_ignores_zips", () => {
  assert.deepEqual(citySuggest(KEYS, "n"), []);
  assert.deepEqual(citySuggest(KEYS, " "), []);
  assert.deepEqual(citySuggest(KEYS, "372"), []);
  assert.deepEqual(citySuggest(KEYS, "37203"), []);
});

test("suggest_prefix_first_then_word_matches_case_and_accent_blind", () => {
  assert.deepEqual(citySuggest(KEYS, "NASH"), ["Nashua, NH", "Nashville, TN", "North Nashville, TN"]);
  assert.deepEqual(citySuggest(KEYS, "canon c"), ["Cañon City, CO"]);
  assert.deepEqual(citySuggest(KEYS, "peñ"), ["Peñuelas, PR"]);
  assert.deepEqual(citySuggest(KEYS, "penu"), ["Peñuelas, PR"]);
});

test("suggest_lists_at_most_10", () => {
  const s = citySuggest(KEYS, "spring");
  assert.equal(s.length, 10);
  assert.ok(s.every((k) => k.toLowerCase().startsWith("spring")));
});

const typoCities = new Function(`${fns("normPlace", "editDistance", "typoCities")}; return typoCities;`)();

test("edit_distance_counts_single_edits", () => {
  const editDistance = new Function(`${fns("editDistance")}; return editDistance;`)();
  assert.equal(editDistance("nashville", "nashville"), 0);
  assert.equal(editDistance("nashvile", "nashville"), 1);
  assert.equal(editDistance("nashvlle", "nashville"), 1);
  assert.equal(editDistance("nahsville", "nashville"), 2);
  assert.equal(editDistance("", "abc"), 3);
});

test("typo_suggests_close_city_names", () => {
  assert.deepEqual(typoCities(KEYS, "Nashvile"), ["Nashville, TN"]);
  assert.deepEqual(typoCities(KEYS, "Nashvile, TN"), ["Nashville, TN"]);
  assert.deepEqual(typoCities(KEYS, "memphs tn"), ["Memphis, TN"]);
  assert.deepEqual(typoCities(KEYS, "Sprngfield"), ["Springfield, IL", "Springfield, MA", "Springfield, MO"]);
  assert.deepEqual(typoCities(KEYS, "Springfeld, MO"), ["Springfield, MO"]); // the state narrows it
});

test("typo_closest_first_and_nothing_for_far_or_short", () => {
  assert.deepEqual(typoCities(KEYS, "Bostn"), ["Boston, MA"]);
  assert.deepEqual(typoCities(KEYS, "Austen"), ["Austin, TX"]);
  assert.deepEqual(typoCities(KEYS, "zzzzzz"), []);
  assert.deepEqual(typoCities(KEYS, "ab"), []); // too short to guess
  assert.deepEqual(typoCities(KEYS, "37203"), []);
});

const CITIES = { "Nashville, TN": [36.16, -86.78], "Memphis, TN": [35.1, -90.0] };
const loadGeocode = (cities) => new Function("data",
  `let cities = null; const getJSON = async () => data; ${fns("normPlace", "matchCity", "editDistance", "typoCities", "placeLabel", "placesFor", "placeIndex", "geocode")}; return geocode;`)(cities);

test("geocode_offers_typo_guesses_as_choices", async () => {
  const geocode = loadGeocode(CITIES);
  assert.deepEqual(await geocode("Nashvile"), { choices: ["Nashville, TN"] });
  assert.equal(await geocode("Qqqqqq"), null);
});
