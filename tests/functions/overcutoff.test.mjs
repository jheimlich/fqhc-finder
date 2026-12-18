import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Above the last sliding-fee level a priced card said only "full charge"; unpriced cards said "can't be turned away".
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};

test("priced_card_above_the_last_level_keeps_the_reassurance", () => {
  assert.match(grab("priceBlock"), /if \(tier === -1\) \{[\s\S]*className: "over", textContent: t\("g_full"\)/);
});

test("full_fee_guidance_mentions_self_pay_price_and_insurance_help", () => {
  assert.match(src, /g_full: "You may pay the full fee, but you can't be turned away\. Ask for the self-pay price/);
  assert.match(src, /help you sign up for free\."/);
  assert.match(src, /g_full: "Puede que pague la tarifa completa, pero no lo pueden rechazar\./);
});

test("zero_percent_off_reads_full_charge", () => {
  const t = (k, a) => ({ pctOff: `${a}% off`, fullCharge: "full charge", na: "ask the center", costPlus: `cost + $${a}` })[k];
  const fmtFee = new Function("t", `${grab("fmtFee")}; return fmtFee;`)(t);
  assert.equal(fmtFee("percent_discount", 0), "full charge");
  assert.equal(fmtFee("percent_discount", 20), "20% off");
});
