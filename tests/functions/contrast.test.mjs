import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Accessibility walkthrough: orange #d9622b text on the card background is 3.61:1; small text needs 4.5:1 (WCAG 1.4.3).
const css = readFileSync(new URL("../../public/styles.css", import.meta.url), "utf8");
const lum = (hex) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
const ratio = (a, b) => (Math.max(lum(a), lum(b)) + 0.05) / (Math.min(lum(a), lum(b)) + 0.05);

test("orange_text_meets_aa_contrast", () => {
  const text = css.match(/--accent-text: (#[0-9a-f]{6})/i)?.[1];
  assert.ok(text, "--accent-text not defined");
  for (const bg of ["#fffdf9", "#f3efe6", "#ffffff"]) assert.ok(ratio(text, bg) >= 4.5, `${text} on ${bg}: ${ratio(text, bg).toFixed(2)}`);
  assert.doesNotMatch(css, /[^-]color: var\(--accent\)/, "text must use --accent-text, not --accent");
});
