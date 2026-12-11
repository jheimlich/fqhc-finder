import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Owner and test-agent visits must not land in the usage counts: ?nocount turns counting off in this
// browser (remembered), ?count turns it back on. Both are removed from the address bar.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const body = src.match(/function countSwitch\([\s\S]*?\n}\n/);

test("countSwitch_exists", () => assert.ok(body, "countSwitch not found in public/app.js"));

const countSwitch = body && new Function(`${body[0]}; return countSwitch;`)();

test("nocount_turns_off_and_is_removed", () => {
  assert.deepEqual(countSwitch("https://x.org/?q=40202&nocount", null), { off: true, url: "https://x.org/?q=40202" });
});

test("count_turns_back_on", () => {
  assert.deepEqual(countSwitch("https://x.org/?count", "1"), { off: false, url: "https://x.org/" });
});

test("remembered_without_param", () => {
  assert.deepEqual(countSwitch("https://x.org/?q=1", "1"), { off: true, url: null });
  assert.deepEqual(countSwitch("https://x.org/?q=1", null), { off: false, url: null });
});

test("countEvent_respects_switch", () => {
  assert.match(src, /function countEvent[\s\S]*?if \(countingOff\) return;/);
});
