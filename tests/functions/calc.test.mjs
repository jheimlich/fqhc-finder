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
  new Function("household", "fpg", "state", "$", "document", "t",
    `${grab("povertyLine")}${fpgPctSrc}${guidanceSrc}${grab("calcState")}${grab("showCalcResult")}; showCalcResult();`)(
    household, fpg, state, () => out, document, t);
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

test("summary_updates_after_a_search", () => {
  assert.match(grab("run"), /if \(fpg\) showCalcResult\(\);/);
});
