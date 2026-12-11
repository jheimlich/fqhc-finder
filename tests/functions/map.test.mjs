import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`(?:async )?function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};
const T = { call: "Call", directions: "Directions" };
const { popupLinks, dirURL } = new Function("t",
  `${grab("addrText")}${grab("dirURL")}${grab("popupLinks")}; return { popupLinks, dirURL };`)((k) => T[k]);

const S = { n: "Downtown Clinic", a: "100 Main St", c: "Nashville", s: "TN", z: "37203", p: "(615) 555-1234" };

test("directions_url_is_google_maps_to_the_address", () => {
  assert.equal(dirURL(S), "https://www.google.com/maps/dir/?api=1&destination=100%20Main%20St%2C%20Nashville%2C%20TN%2037203");
});

test("popup_has_call_and_directions", () => {
  assert.deepEqual(popupLinks(S), [
    { kind: "call", href: "tel:6155551234", text: "Call (615) 555-1234" },
    { kind: "directions", href: dirURL(S), text: "Directions" },
  ]);
});

test("popup_without_phone_still_has_directions", () => {
  assert.deepEqual(popupLinks({ ...S, p: "" }).map((l) => l.kind), ["directions"]);
});

test("card_uses_the_same_directions_url", () => {
  assert.match(grab("card"), /dir\.href = dirURL\(s\)/);
});

test("map_shows_every_result_not_just_this_page", () => {
  const body = grab("updateMap");
  assert.doesNotMatch(body, /state\.shown/);
  assert.match(body, /for \(const s of state\.results\)/);
});
