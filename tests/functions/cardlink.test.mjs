import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// All four walkthrough personas got stuck: a result card never linked to the center's page (the full fee table).
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const html = readFileSync(new URL("../../public/index.html", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};
const centerHref = new Function(`${grab("centerHref")}; return centerHref;`)();

test("center_href_matches_the_built_page_path", () => {
  // scripts/build_pages.py: center_path(oid) = "center/" + slugify(oid) + "/", Spanish under /es/.
  assert.equal(centerHref("053200", "en"), "/center/053200/");
  assert.equal(centerHref("05E01424", "en"), "/center/05e01424/");
  assert.equal(centerHref("05E01424", "es"), "/es/center/05e01424/");
});

test("card_name_is_a_link_to_the_center_page", () => {
  const tpl = html.slice(html.indexOf('<template id="card-tpl">'), html.indexOf("</template>"));
  assert.match(tpl, /<h3 class="name"><a><\/a><\/h3>/);
  assert.match(grab("card"), /\.name a"\);[\s\S]*href = centerHref\(s\.oid, lang\)/);
});

test("source_links_name_the_center_for_screen_readers", () => {
  assert.match(grab("priceBlock"), /setAttribute\("aria-label", t\("sourceFor", s\.n\)\)/);
  assert.match(src, /sourceFor: \(n\) => `Fee schedule source for \$\{n\}`/);
});
