import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Search cards link to the report forms on the center page.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const html = readFileSync(new URL("../../public/index.html", import.meta.url), "utf8");
const card = src.match(/function card\([\s\S]*?\n}\n/)[0];

test("cards_link_to_the_report_forms", () => {
  assert.match(html, /<p class="report-link"><a><\/a><\/p>/);
  assert.match(card, /\.report-link a/);
  assert.match(card, /centerHref\(s\.oid, lang\)\}#report/);
  assert.match(src, /reportLink: "Report a problem or send a fee schedule"/);
  assert.match(src, /reportLink: "Reportar un error o enviar una escala de tarifas"/);
});
