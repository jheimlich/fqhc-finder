import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// app.js is a browser script, not a module: load just the calculator functions from it.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const fpg = JSON.parse(readFileSync(new URL("../../pricing/fpg.json", import.meta.url), "utf8"));
const grab = (name) => {
  const m = src.match(new RegExp(`function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};
const fpgPctSrc = src.match(/const fpgPct = [^\n]*\n/)[0];
const guidanceSrc = src.match(/const guidanceKey = [^\n]*\n/)[0];

// showCalcResult with a fake #calc-result; returns the text it wrote.
function summary(household, st) {
  const out = { textContent: "", parts: [], set innerHTML(_v) { this.parts = []; }, append(...p) { this.parts.push(...p); } };
  const document = { createElement: () => ({}) };
  const state = { origin: st.origin ?? null, results: st.results ?? null };
  const t = (k, ...a) => (k === "pctLine" ? `pct=${a[0]}` : k);
  new Function("household", "fpg", "state", "$", "document", "t", "pricing",
    `${grab("povertyLine")}${fpgPctSrc}${guidanceSrc}${grab("calcState")}${grab("calcNext")}${grab("showCalcResult")}; showCalcResult();`)(
    household, fpg, state, () => out, document, t, {});
  return out.parts.map((p) => (typeof p === "string" ? p : p.textContent)).join("");
}

test("calc_state_is_first_result_then_origin_then_none", () => {
  const calcState = new Function(`${grab("calcState")}; return calcState;`)();
  assert.equal(calcState({ label: "Anchorage, AK" }, [{ s: "HI" }]), "HI");
  assert.equal(calcState({ label: "Anchorage, AK" }, []), "AK");
  assert.equal(calcState({ label: "99501" }, null), "");
  assert.equal(calcState(null, null), "");
});

test("alaska_and_hawaii_use_their_own_poverty_line", () => {
  const hh = { size: 2, income: 30000 };
  const lower48 = summary(hh, {});
  const ak = summary(hh, { results: [{ s: "AK" }] });
  const hi = summary(hh, { origin: { label: "Hilo, HI" }, results: [] });
  assert.match(lower48, /pct=\d+/);
  assert.notEqual(ak.match(/pct=\d+/)[0], lower48.match(/pct=\d+/)[0]);
  assert.notEqual(hi.match(/pct=\d+/)[0], lower48.match(/pct=\d+/)[0]);
  assert.equal(summary(hh, { results: [{ s: "TN" }] }).match(/pct=\d+/)[0], lower48.match(/pct=\d+/)[0]);
});

test("clear_button_is_labeled_in_both_languages", () => {
  const strings = new Function(`${src.match(/const STRINGS = \{[\s\S]*?\n\};\n/)[0]} return STRINGS;`)();
  assert.equal(strings.en.calcClear, "Clear my info");
  assert.equal(strings.es.calcClear, "Borrar mis datos");
  const html = readFileSync(new URL("../../public/index.html", import.meta.url), "utf8");
  assert.match(html, /<button type="button" id="calc-clear"[^>]*data-i18n="calcClear"[^>]*>Clear my info<\/button>/);
  assert.match(src, /\$\("#calc-clear"\)\.addEventListener\("click", clearHousehold\)/);
});

test("clearing_forgets_household_and_rerenders_without_prices", () => {
  const calls = [];
  const storage = { household: "{}", removeItem(k) { delete this[k]; } };
  const form = { reset() { calls.push("reset"); } };
  const get = new Function("sessionStorage", "$", "state", "render", "showCalcResult", "updateClear",
    `let household = { size: 2, income: 1 }; ${grab("clearHousehold")}; clearHousehold(); return () => household;`)(
    storage, (s) => (s === "#calc-form" ? form : null), { results: [1] },
    (focus) => calls.push(`render:${focus}`), () => calls.push("summary"), () => calls.push("hide-clear"));
  assert.equal(get(), null);
  assert.equal(storage.household, undefined);
  assert.deepEqual(calls, ["reset", "hide-clear", "summary", "render:false"]);
});

test("empty_income_clears_instead_of_erroring", () => {
  assert.match(src, /if \(!\$\("#income"\)\.value\.trim\(\)\) \{ clearHousehold\(\); return; \}/);
});

test("summary_updates_after_a_search", () => {
  assert.match(grab("run"), /if \(fpg\) showCalcResult\(\);/);
});
