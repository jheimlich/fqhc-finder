import { test } from "node:test";
import assert from "node:assert/strict";
import { clean, onRequestPost } from "../../functions/api/count.js";

const DAY = "2026-12-09";

function fakeDB({ fail = false } = {}) {
  const calls = [];
  return {
    calls,
    prepare(sql) {
      return {
        bind(...args) {
          return { run: async () => { if (fail) throw new Error("db down"); calls.push({ sql, args }); } };
        },
      };
    },
  };
}

function req(body, headers = {}) {
  return new Request("https://communityhealthfinder.org/api/count", {
    method: "POST", body: typeof body === "string" ? body : JSON.stringify(body), headers,
  });
}

test("clean_search_buckets", () => {
  assert.deepEqual(clean({ e: "search", zip3: "418", found: 0, priced: 0 }, DAY),
    { day: DAY, event: "search", zip3: "418", state: "", found: "0", priced: "0", lang: "" });
  const f = (n) => clean({ e: "search", found: n }, DAY).found;
  assert.equal(f(1), "1-2");
  assert.equal(f(2), "1-2");
  assert.equal(f(3), "3-9");
  assert.equal(f(9), "3-9");
  assert.equal(f(12), "10+");
  assert.equal(f("no_place"), "no_place");
  assert.equal(clean({ e: "search", priced: 2 }, DAY).priced, "1+");
});

test("clean_rejects_bad_values", () => {
  const c = (o) => clean({ e: "search", ...o }, DAY);
  assert.equal(c({ zip3: "12345" }).zip3, "");
  assert.equal(c({ zip3: "4a8" }).zip3, "");
  assert.equal(c({ state: "<script>" }).state, "");
  assert.equal(c({ state: "ZZ" }).state, "");
  assert.equal(c({ state: "ky" }).state, "KY");
  assert.equal(c({ found: -1 }).found, "");
  assert.equal(c({ found: "lots" }).found, "");
  assert.equal(c({ found: 2.5 }).found, "");
  assert.equal(c({ priced: -3 }).priced, "");
  assert.equal(clean({ e: "view", lang: "fr" }, DAY).lang, "");
  assert.equal(clean({ e: "hack" }, DAY), null);
  assert.equal(clean("x", DAY), null);
  assert.equal(clean(null, DAY), null);
  assert.equal(clean([], DAY), null);
});

test("clean_drops_fields_not_for_event", () => {
  const call = clean({ e: "call", state: "TN", zip3: "372", lang: "es", found: 4 }, DAY);
  assert.deepEqual([call.state, call.zip3, call.lang, call.found], ["TN", "", "", ""]);
  const view = clean({ e: "view", lang: "es", state: "TN" }, DAY);
  assert.deepEqual([view.lang, view.state], ["es", ""]);
});

test("post_upserts_one_row", async () => {
  const DB = fakeDB();
  const body = { e: "search", zip3: "372", state: "TN", found: 5, priced: 1 };
  const res = await onRequestPost({ request: req(body), env: { DB } });
  assert.equal(res.status, 204);
  assert.equal(DB.calls.length, 1);
  assert.match(DB.calls[0].sql, /ON CONFLICT/);
  assert.match(DB.calls[0].sql, /n = n \+ 1/);
  const today = new Date().toISOString().slice(0, 10);
  const c = clean(body, today);
  assert.deepEqual(DB.calls[0].args, [c.day, c.event, c.zip3, c.state, c.found, c.priced, c.lang]);
});

test("post_ignores_garbage_and_errors", async () => {
  const DB = fakeDB();
  assert.equal((await onRequestPost({ request: req("{not json"), env: { DB } })).status, 204);
  assert.equal((await onRequestPost({ request: req({ e: "view", pad: "x".repeat(1100) }), env: { DB } })).status, 204);
  assert.equal((await onRequestPost({ request: req({ e: "hack" }), env: { DB } })).status, 204);
  assert.equal(DB.calls.length, 0);
  const broken = fakeDB({ fail: true });
  assert.equal((await onRequestPost({ request: req({ e: "view", lang: "en" }), env: { DB: broken } })).status, 204);
  assert.equal((await onRequestPost({ request: req({ e: "view", lang: "en" }), env: {} })).status, 204);
});

test("post_ignores_other_sites", async () => {
  const DB = fakeDB();
  await onRequestPost({ request: req({ e: "view", lang: "en" }, { Origin: "https://evil.example" }), env: { DB } });
  assert.equal(DB.calls.length, 0);
  await onRequestPost({ request: req({ e: "view", lang: "en" }, { Origin: "https://communityhealthfinder.org" }), env: { DB } });
  await onRequestPost({ request: req({ e: "view", lang: "en" }), env: { DB } });
  assert.equal(DB.calls.length, 2);
});

test("post_skips_big_body_by_content_length", async () => {
  const DB = fakeDB();
  let read = false;
  const request = req({ e: "view", lang: "en" }, { "Content-Length": "5000000" });
  const orig = request.text.bind(request);
  request.text = async () => { read = true; return orig(); };
  assert.equal((await onRequestPost({ request, env: { DB } })).status, 204);
  assert.equal(read, false);
  assert.equal(DB.calls.length, 0);
});

test("post_null_origin_dropped_quietly", async () => {
  const DB = fakeDB();
  const errors = [];
  const old = console.error;
  console.error = (...a) => errors.push(a);
  try {
    await onRequestPost({ request: req({ e: "view", lang: "en" }, { Origin: "null" }), env: { DB } });
  } finally { console.error = old; }
  assert.equal(DB.calls.length, 0);
  assert.deepEqual(errors, []);
});
