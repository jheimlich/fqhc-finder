import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// app.js is a browser script, not a module: load the strings and the fee functions from it.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};
const strings = src.match(/const STRINGS = \{[\s\S]*?\n\};\n/)[0];
const load = (lang) => new Function(
  `${strings} const lang = ${JSON.stringify(lang)};
   const t = (k, ...a) => { const v = STRINGS[lang][k] ?? STRINGS.en[k]; return typeof v === "function" ? v(...a) : v; };
   ${grab("fmtFee")}${grab("levelType")}${grab("feeAt")}; return { fmtFee, levelType, feeAt };`)();

// Park DuValle style: $25 nominal fee at the lowest level, then billed a share of the charges.
const mixed = { service: "medical", primary: true, type: "percent_discount",
  types: ["flat", "percent_discount", "percent_discount", "percent_discount", "percent_discount"],
  amounts: [25, 80, 60, 40, 20] };
const plain = { service: "medical", primary: true, type: "flat", amounts: [10, 20, 30, 40] };

test("each_level_uses_its_own_type", () => {
  const { feeAt } = load("en");
  assert.equal(feeAt(mixed, 0), "$25");
  assert.equal(feeAt(mixed, 1), "80% off");
  assert.equal(feeAt(mixed, 4), "20% off");
  assert.equal(feeAt(mixed, -1), "full charge");
});

test("rows_without_types_use_type", () => {
  const { feeAt, levelType } = load("en");
  assert.equal(levelType(plain, 2), "flat");
  assert.equal(feeAt(plain, 2), "$30");
  assert.equal(feeAt({ ...plain, amounts: [10, null, 30, 40] }, 1), "ask the center");
});

test("spanish_mixed_row", () => {
  const { feeAt } = load("es");
  assert.equal(feeAt(mixed, 0), "$25");
  assert.equal(feeAt(mixed, 2), "60% de descuento");
  assert.equal(feeAt(mixed, -1), "tarifa completa");
});

test("price_block_uses_feeAt", () => {
  assert.match(grab("priceBlock"), /feeAt\(f, tier\)/);
  assert.doesNotMatch(grab("priceBlock"), /fmtFee\(f\.type/);
});
