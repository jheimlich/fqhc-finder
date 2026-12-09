import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// app.js is a browser script, not a module: load just this one function from it.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const body = src.match(/function searchCountFields\([\s\S]*?\n}\n/);
assert.ok(body, "searchCountFields not found in public/app.js");
const searchCountFields = new Function(`${body[0]}; return searchCountFields;`)();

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
