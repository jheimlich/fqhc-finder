import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Walkthrough (Spanish): a shared search link opened in English, the distance menu and map buttons stayed English,
// and the medicine link went to an English-only site without saying so.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};
const strings = new Function(`${src.match(/const STRINGS = \{[\s\S]*?\n\};\n/)[0]} return STRINGS;`)();

test("spanish_keeps_lang_es_in_the_url_so_a_shared_link_opens_in_spanish", () => {
  const langURL = new Function(`${grab("setParam")} ${grab("langURL")} return langURL;`)();
  assert.equal(langURL("https://x.org/?q=Bronx%2C+NY&r=25", "es"), "https://x.org/?q=Bronx%2C+NY&r=25&lang=es");
  assert.equal(langURL("https://x.org/?q=1&lang=es", "en"), "https://x.org/?q=1");
  assert.equal(langURL("https://x.org/?q=1&lang=es", "es"), "https://x.org/?q=1&lang=es");
  assert.match(grab("applyLang"), /history\.replaceState\(null, "", langURL\(location\.href, lang\)\)/);
});

test("distance_menu_reads_millas_in_spanish", () => {
  assert.equal(strings.en.radiusOpt(5), "5 mi");
  assert.equal(strings.es.radiusOpt(25), "25 millas");
  assert.match(grab("applyLang"), /#radius option[\s\S]*radiusOpt/);
});

test("map_zoom_buttons_and_label_follow_the_language", () => {
  assert.equal(strings.es.zoomIn, "Acercar");
  assert.equal(strings.es.zoomOut, "Alejar");
  assert.equal(strings.es.mapLabel, "Mapa de los centros de salud encontrados");
  assert.match(grab("updateMap"), /zoomControl: false/);
  assert.match(grab("mapLang"), /zoomInTitle: t\("zoomIn"\), zoomOutTitle: t\("zoomOut"\)/);
  assert.match(grab("mapLang"), /aria-label", t\("mapLabel"\)/);
  assert.match(grab("applyLang"), /mapLang\(\)/);
});
