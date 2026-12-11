import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// app.js is a browser script, not a module: load just these functions from it.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const load = (name) => {
  const body = src.match(new RegExp(`function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(body, `${name} not found in public/app.js`);
  return new Function(`${body[0]}; return ${name};`)();
};

test("lang_param_is_read_then_removed_from_the_url", () => {
  const langFromURL = load("langFromURL");
  assert.deepEqual(langFromURL("https://x.org/?q=Nashville%2C%20TN&lang=es"),
    { lang: "es", url: "https://x.org/?q=Nashville%2C+TN" });
  assert.deepEqual(langFromURL("https://x.org/?lang=es"), { lang: "es", url: "https://x.org/" });
  assert.deepEqual(langFromURL("https://x.org/?q=1"), { lang: null, url: "https://x.org/?q=1" });
});

test("english_pages_pass_lang_en_and_it_is_stored", () => {
  const langFromURL = load("langFromURL");
  // English static pages link to /?lang=en, so a visitor who read Spanish earlier gets English here.
  assert.deepEqual(langFromURL("https://x.org/?q=37203&lang=en"), { lang: "en", url: "https://x.org/?q=37203" });
  const strings = new Function(`${src.match(/const STRINGS = \{[\s\S]*?\n\};\n/)[0]} return STRINGS;`)();
  assert.ok(strings.en && strings.es);
  // Stored whenever it is a language we have, en included.
  assert.match(src, /if \(STRINGS\[fromURL\.lang\]\) localStorage\.setItem\("lang", fromURL\.lang\)/);
});

test("lang_param_is_stored_so_the_toggle_wins_later", () => {
  assert.match(src, /const fromURL = langFromURL\(location\.href\);/);
  assert.match(src, /localStorage\.setItem\("lang", fromURL\.lang\)/);
  assert.match(src, /history\.replaceState\(null, "", fromURL\.url\)/);
});

test("browse_by_state_link_follows_language", () => {
  const browseHref = load("browseHref");
  assert.equal(browseHref("es"), "/es/state/");
  assert.equal(browseHref("en"), "/state/");
  assert.match(src, /\$\("#browse"\)\.href = browseHref\(lang\)/);
});
