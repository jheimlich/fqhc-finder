import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Walkthroughs: "See my costs" answered "117% of the federal poverty guideline" with no dollars and no pointer to the
// prices on the cards; the old answer stayed up after the income changed; and it didn't run the typed search.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};
const calcNext = new Function(`${grab("calcNext")}; return calcNext;`)();

test("calc_answer_points_to_the_prices", () => {
  assert.deepEqual(calcNext(null, {}), ["calcSearch"]);
  const results = [{ oid: "a" }, { oid: "b" }, { oid: "c" }];
  assert.deepEqual(calcNext(results, { a: {}, c: {} }), ["calcPriced", 2, 3]);
  assert.deepEqual(calcNext(results, {}), ["calcNoneHere", 3]);
  assert.match(grab("showCalcResult"), /t\(\.\.\.calcNext\(state\.results, pricing\)\)/);
  assert.match(src, /calcPriced: \(n, m\) => `Your estimated prices are on \$\{n\} of the \$\{m\} centers below/);
});

test("changing_the_income_clears_the_old_answer", () => {
  assert.match(src, /\$\("#income"\)\.addEventListener\("input", \(\) => \{ updateClear\(\); \$\("#calc-result"\)\.textContent = ""; \}\)/);
});

test("see_my_costs_runs_the_typed_search_when_there_are_no_results", () => {
  assert.match(src, /if \(!state\.results && \$\("#q"\)\.value\.trim\(\)\) searchText\(\$\("#q"\)\.value\);/);
});
