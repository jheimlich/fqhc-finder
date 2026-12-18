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
const helpers = () => ["normPlace", "matchCity", "editDistance", "typoCities", "placeLabel", "placesFor", "placeIndex"].filter((n) => src.includes(`function ${n}(`)).map(grab).join("");

const CITIES = {
  ", FM": [6.9, 158.2],
  "Kolonia, FM": [6.96, 158.21],
  "Nashville, TN": [36.16, -86.78],
};
const loadGeocode = (cities) => new Function("data",
  `let cities = null; const getJSON = async () => data; ${helpers()}${grab("geocode")}; return geocode;`)(cities);

test("query_without_letters_is_not_a_place", async () => {
  const geocode = loadGeocode(CITIES);
  assert.equal(await geocode("1234"), null);
  assert.equal(await geocode(" , "), null);
  assert.equal(await geocode("!!!"), null);
  assert.equal((await geocode("Nashville, TN")).label, "Nashville, TN");
});

const KEYS = ["Canon, GA", "Cañon City, CO", "Kolonia, FM", "Memphis, TN", "Nashua, NH", "Nashville, TN",
  "Peoria, AZ", "Peoria, IL", "Springfield Gardens, NY", "Springfield, IL", "Springfield, MA", "Springfield, MO",
  "Springdale, AR", "Springdale, UT", "Springer, NM", "Springhill, LA", "Springville, UT", "Springtown, TX"].sort();
const matchCity = new Function(`${helpers()}; return matchCity;`)();

test("bare_name_prefers_exact_matches_and_asks_when_several", () => {
  assert.deepEqual(matchCity(KEYS, "Springfield"), { choices: ["Springfield, IL", "Springfield, MA", "Springfield, MO"] });
  assert.deepEqual(matchCity(KEYS, "  SPRINGFIELD "), { choices: ["Springfield, IL", "Springfield, MA", "Springfield, MO"] });
  assert.deepEqual(matchCity(KEYS, "Memphis"), { hit: "Memphis, TN" });
  assert.deepEqual(matchCity(KEYS, "canon city"), { hit: "Cañon City, CO" }); // accents ignored
  assert.deepEqual(matchCity(KEYS, "Canon"), { hit: "Canon, GA" }); // exact beats the prefix match
});

test("bare_prefix_asks_when_several_and_lists_at_most_8", () => {
  assert.deepEqual(matchCity(KEYS, "Nash"), { choices: ["Nashua, NH", "Nashville, TN"] });
  assert.deepEqual(matchCity(KEYS, "Kolon"), { hit: "Kolonia, FM" });
  assert.deepEqual(matchCity(KEYS, "Springfield G"), { hit: "Springfield Gardens, NY" });
  const many = matchCity(KEYS, "Spring");
  assert.equal(many.choices.length, 8);
  assert.equal(many.choices[0], KEYS.find((k) => k.startsWith("Spring")));
});

test("city_with_state_keeps_old_behavior", () => {
  assert.deepEqual(matchCity(KEYS, "springfield, il"), { hit: "Springfield, IL" });
  assert.deepEqual(matchCity(KEYS, "Springfield IL"), { hit: "Springfield, IL" });
  assert.deepEqual(matchCity(KEYS, "Peoria, A"), { hit: "Peoria, AZ" });
  assert.equal(matchCity(KEYS, "Nowhere, TN"), null);
  assert.equal(matchCity(KEYS, "zzz"), null);
  assert.equal(matchCity(KEYS, "1234"), null);
});

test("geocode_returns_choices_for_ambiguous_names", async () => {
  const cities = Object.fromEntries(KEYS.map((k, i) => [k, [i, -i]]));
  const geocode = loadGeocode(cities);
  assert.deepEqual(await geocode("Springfield"), { choices: ["Springfield, IL", "Springfield, MA", "Springfield, MO"] });
  assert.equal((await geocode("Memphis")).label, "Memphis, TN");
});

test("did_you_mean_buttons_run_that_search", () => {
  const strings = new Function(`${src.match(/const STRINGS = \{[\s\S]*?\n\};\n/)[0]} return STRINGS;`)();
  assert.equal(strings.en.didYouMean, "Did you mean…");
  assert.equal(strings.es.didYouMean, "¿Quiso decir…?");
  const box = { hidden: true, children: [], replaceChildren(...c) { this.children = c; } };
  const q = { value: "Springfield" };
  const ran = [];
  const document = { createElement: () => ({ listeners: {}, addEventListener(e, f) { this.listeners[e] = f; } }) };
  const showChoices = new Function("$", "document", "searchText",
    `${grab("showChoices")}; return showChoices;`)((s) => (s === "#choices" ? box : q), document, (v) => ran.push(v));
  showChoices(["Springfield, IL", "Springfield, MA"]);
  assert.equal(box.hidden, false);
  assert.deepEqual(box.children.map((b) => [b.type, b.textContent]), [["button", "Springfield, IL"], ["button", "Springfield, MA"]]);
  box.children[1].listeners.click();
  assert.equal(q.value, "Springfield, MA");
  assert.deepEqual(ran, ["Springfield, MA"]);
  assert.match(grab("searchText"), /if \(origin\?\.choices\) \{\s*clearResults\(\);\s*setStatus\(t\("didYouMean"\)\);\s*showChoices\(origin\.choices\);\s*revealStatus\(\);/);
  const html = readFileSync(new URL("../../public/index.html", import.meta.url), "utf8");
  assert.match(html, /id="choices"[^>]*hidden/);
});

test("address_skips_blank_parts", () => {
  const addrText = new Function(`${grab("addrText")}; return addrText;`)();
  assert.equal(addrText({ a: "1 Main St", c: "Kolonia", s: "FM", z: "96941" }), "1 Main St, Kolonia, FM 96941");
  assert.equal(addrText({ a: "1 Main St", c: "", s: "FM", z: "96941" }), "1 Main St, FM 96941");
  assert.equal(addrText({ a: "1 Main St", c: "  ", s: "FM", z: "" }), "1 Main St, FM");
  assert.doesNotMatch(grab("card"), /\$\{s\.a\}, \$\{s\.c\}/);
});

test("every_exact_city_match_is_listed", () => {
  // The real data has 12 cities named Springfield; all of them must be offered, not just the first 8.
  const sts = ["CO", "FL", "GA", "IL", "KY", "MA", "MO", "OH", "OR", "PA", "TN", "VT"];
  const keys = [...sts.map((s) => `Springfield, ${s}`), "Springfield Gardens, NY"].sort();
  const r = matchCity(keys, "Springfield");
  assert.equal(r.choices.length, 12);
  assert.ok(r.choices.includes("Springfield, VT"));
});
