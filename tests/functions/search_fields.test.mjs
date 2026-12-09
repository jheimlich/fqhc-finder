import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// app.js is a browser script, not a module: load just this one function from it.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};
const searchCountFields = new Function(`${grab("searchState")}${grab("searchCountFields")}; return searchCountFields;`)();

const site = (d, oid = "x", s = "TN") => ({ d, oid, s });

test("found_counts_25_miles_whatever_radius_was_picked", () => {
  const sites = [site(3), site(12, "p"), site(20), site(40)];
  const f = searchCountFields({ label: "37203" }, sites, { p: {} });
  assert.deepEqual(f, { zip3: "372", state: "TN", found: 3, priced: 1 });
});

test("state_from_city_label_else_nearest_site", () => {
  assert.equal(searchCountFields({ label: "Abbeville, AL" }, [site(2, "x", "GA")], {}).state, "AL");
  assert.equal(searchCountFields({ label: "__me__" }, [site(2, "x", "GA")], {}).state, "GA");
  assert.equal(searchCountFields({ label: "__me__" }, [], {}).zip3, undefined);
});

test("search_state_is_shared_by_calculator", () => {
  const m = src.match(/function searchState\([\s\S]*?\n}\n/);
  assert.ok(m, "searchState not found in public/app.js");
  const searchState = new Function(`${m[0]}; return searchState;`)();
  assert.equal(searchState({ label: "Bristol, VA" }, [site(1, "x", "TN")]), "VA");
  assert.equal(searchState({ label: "37203" }, [site(1, "x", "TN")]), "TN");
  assert.equal(searchState(null, []), "");
  assert.match(src, /countEvent\("calculator", \{ state: searchState\(state\.origin, state\.all\) \}\)/);
});
