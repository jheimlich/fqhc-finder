import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};
const { dentalOnly, cardFees } = new Function(`${grab("dentalOnly")}${grab("cardFees")}; return { dentalOnly, cardFees };`)();

const med = { service: "medical", primary: true, amounts: [35] };
const bh = { service: "behavioral", primary: true, amounts: [5] };
const dent = { service: "dental", primary: true, amounts: [40] };
const extra = { service: "dental", primary: false, amounts: [90] };

test("dental_only_by_name_same_rule_as_build_pages", () => {
  assert.equal(dentalOnly("Northside Dental Clinic"), true);
  assert.equal(dentalOnly("Smith Dentistry"), true);
  assert.equal(dentalOnly("Medical and Dental Center"), false);
  assert.equal(dentalOnly("Dentonville Clinic"), false);
  assert.equal(dentalOnly(""), false);
});

test("dental_site_without_dental_row_gets_ask_line_first", () => {
  const rows = cardFees({ fees: [med, bh, extra] }, "Northside Dental Clinic");
  assert.deepEqual(rows.map((f) => f.service), ["dental", "medical", "behavioral"]);
  assert.equal(rows[0].amounts, null);
});

test("dental_site_with_dental_row_puts_it_first", () => {
  const rows = cardFees({ fees: [med, bh, dent] }, "Northside Dental Clinic");
  assert.deepEqual(rows, [dent, med, bh]);
});

test("other_sites_keep_schedule_order", () => {
  assert.deepEqual(cardFees({ fees: [med, extra, bh] }, "Downtown Clinic"), [med, bh]);
});
