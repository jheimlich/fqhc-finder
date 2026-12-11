import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const html = readFileSync(new URL("../../public/404.html", import.meta.url), "utf8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)?.[1];

function visit(pathname, search = "", hash = "") {
  let went = null;
  const location = { pathname, search, hash, replace(u) { went = u; } };
  new Function("location", script)(location);
  return went;
}

test("uppercase_paths_go_to_the_lowercase_page", () => {
  assert.ok(script, "no inline script in public/404.html");
  assert.equal(visit("/center/04E00055/"), "/center/04e00055/");
  assert.equal(visit("/City/TN/Nashville/", "?q=Ab", "#Top"), "/city/tn/nashville/?q=Ab#Top");
});

test("real_misses_stay_on_the_bilingual_404", () => {
  assert.equal(visit("/center/nope/"), null);
  assert.match(html, /Page not found/);
  assert.match(html, /Esta página no existe/);
});
