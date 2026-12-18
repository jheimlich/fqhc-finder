import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const html = readFileSync(new URL("../../public/index.html", import.meta.url), "utf8");
const css = readFileSync(new URL("../../public/styles.css", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};

test("search_page_title_follows_the_language", () => {
  assert.match(grab("applyLang"), /document\.title = t\("pageTitle"\)/);
  assert.match(src, /pageTitle: "Find a Community Health Center — low-cost care near you"/);
  assert.match(src, /pageTitle: "Encuentre un centro de salud comunitario — atención de bajo costo cerca de usted"/);
});

test("card_actions_come_before_the_price_block", () => {
  const tpl = html.slice(html.indexOf('<template id="card-tpl">'), html.indexOf("</template>"));
  assert.ok(tpl.indexOf('class="actions"') < tpl.indexOf('class="price"'), "Call must be reached before the source link");
});

test("price_block_spans_the_card_below_the_buttons", () => {
  assert.match(css.replace(/\s+/g, " "), /\.card > \.price \{ grid-column: 1 \/ -1;/);
});

test("fee_tables_show_a_scroll_shadow_when_wider_than_the_screen", () => {
  const wrap = css.replace(/\s+/g, " ").match(/\.table-wrap \{[^}]*\}/)[0];
  assert.match(wrap, /overflow-x: auto/);
  assert.match(wrap, /background-attachment: local, local, scroll, scroll/);
});

const placeLabel = new Function(`${grab("placeLabel")}; return placeLabel;`)();

test("heading_keeps_the_accents_the_user_typed", () => {
  assert.equal(placeLabel("Canon City, CO", "Cañon City"), "Cañon City, CO");
  assert.equal(placeLabel("Canon City, CO", "cañon city, co"), "Cañon City, CO");
  assert.equal(placeLabel("Penuelas, PR", " Peñuelas "), "Peñuelas, PR");
  assert.equal(placeLabel("Nashville, TN", "nashville"), "Nashville, TN");
  assert.equal(placeLabel("Canon City, CO", "Canon"), "Canon City, CO"); // a prefix: nothing to copy
  assert.equal(placeLabel("Peñuelas, PR", "penuelas"), "Peñuelas, PR"); // never strips the data's accents
});

test("geocode_label_uses_typed_accents", async () => {
  const fns = ["normPlace", "matchCity", "editDistance", "typoCities", "placeLabel", "placesFor", "placeIndex", "geocode"].map(grab).join("");
  const geocode = new Function("data", `let cities = null; const getJSON = async () => data; ${fns}; return geocode;`)(
    { "Canon City, CO": [38.4, -105.2] });
  assert.equal((await geocode("Cañon City")).label, "Cañon City, CO");
});

test("clear_button_only_when_there_is_something_to_clear", () => {
  const showClear = new Function(`${grab("showClear")}; return showClear;`)();
  assert.equal(showClear(null, ""), false);
  assert.equal(showClear(null, "  "), false);
  assert.equal(showClear(null, "24,000"), true);
  assert.equal(showClear({ size: 1, income: 1 }, ""), true);
  assert.match(html, /<button type="button" id="calc-clear"[^>]* hidden/);
});
