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
const helpers = () => ["normPlace", "matchCity"].filter((n) => src.includes(`function ${n}(`)).map(grab).join("");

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

test("address_skips_blank_parts", () => {
  const addrText = new Function(`${grab("addrText")}; return addrText;`)();
  assert.equal(addrText({ a: "1 Main St", c: "Kolonia", s: "FM", z: "96941" }), "1 Main St, Kolonia, FM 96941");
  assert.equal(addrText({ a: "1 Main St", c: "", s: "FM", z: "96941" }), "1 Main St, FM 96941");
  assert.equal(addrText({ a: "1 Main St", c: "  ", s: "FM", z: "" }), "1 Main St, FM");
  assert.doesNotMatch(grab("card"), /\$\{s\.a\}, \$\{s\.c\}/);
});
