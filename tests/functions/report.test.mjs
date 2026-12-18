import { test } from "node:test";
import assert from "node:assert/strict";
import { cleanReport, onRequestPost } from "../../functions/api/report.js";

// "Report a wrong price" and "Is this your center? Send us your schedule": a plain HTML form on center pages posts
// here. Nothing on the site changes; reports wait for a person in the daily digest.
const DAY = "2026-12-18";
const HOST = "https://communityhealthfinder.org";

function fakeDB({ today = 0, fail = false } = {}) {
  const runs = [];
  return {
    runs,
    prepare(sql) {
      return {
        bind(...args) {
          return {
            first: async () => ({ n: sql.includes("oid = ?") ? today : 0 }),
            run: async () => { if (fail) throw new Error("db down"); runs.push({ sql, args }); },
          };
        },
      };
    },
  };
}

function post(fields, { origin = HOST } = {}) {
  const headers = { "Content-Type": "application/x-www-form-urlencoded" };
  if (origin) headers.Origin = origin;
  return new Request(`${HOST}/api/report`, { method: "POST", headers, body: new URLSearchParams(fields).toString() });
}

test("clean_report_keeps_only_known_fields", () => {
  const r = cleanReport({ oid: "012070", kind: "price", note: "  Visit is $40 now, not $25 ", lang: "en", extra: "x" }, DAY);
  assert.deepEqual(r, { day: DAY, oid: "012070", kind: "price", note: "Visit is $40 now, not $25", url: "", email: "",
    lang: "en" });
});

test("clean_report_rejects_bad_input", () => {
  assert.equal(cleanReport({ oid: "../x", kind: "price", note: "hi" }, DAY), null, "bad center id");
  assert.equal(cleanReport({ oid: "012070", kind: "delete", note: "hi" }, DAY), null, "unknown kind");
  assert.equal(cleanReport({ oid: "012070", kind: "price", note: "   " }, DAY), null, "nothing said");
  assert.equal(cleanReport({ oid: "012070", kind: "price", note: "x".repeat(1001) }, DAY), null, "note too long");
  assert.equal(cleanReport({ oid: "012070", kind: "price", note: "hi", website: "spam.example" }, DAY), null, "honeypot");
});

test("only_a_schedule_report_keeps_a_link_or_an_email", () => {
  const s = cleanReport({ oid: "012070", kind: "schedule", url: "https://clinic.org/sfs.pdf", email: "staff@clinic.org" }, DAY);
  assert.equal(s.url, "https://clinic.org/sfs.pdf");
  assert.equal(s.email, "staff@clinic.org");
  const p = cleanReport({ oid: "012070", kind: "price", note: "wrong", url: "https://x.org", email: "a@b.co" }, DAY);
  assert.equal(p.url, "");
  assert.equal(p.email, "", "a patient's email is never stored");
  assert.equal(cleanReport({ oid: "012070", kind: "schedule", url: "javascript:alert(1)" }, DAY), null);
  assert.equal(cleanReport({ oid: "012070", kind: "schedule", url: "https://c.org/a", email: "not an email" }, DAY).email, "");
});

test("a_report_is_stored_and_the_visitor_gets_a_thank_you_page_in_their_language", async () => {
  const DB = fakeDB();
  const res = await onRequestPost({ request: post({ oid: "012070", kind: "closed", note: "Shut in November", lang: "es" }),
    env: { DB } });
  assert.equal(res.status, 200);
  const html = await res.text();
  assert.match(html, /Gracias/);
  assert.match(html, /href="\/es\/center\/012070\/"/);
  const ins = DB.runs.find((r) => r.sql.startsWith("INSERT INTO reports"));
  assert.ok(ins, "inserted");
  assert.deepEqual(ins.args, [DAY_OF(), "012070", "closed", "Shut in November", "", "", "es"]);
});

function DAY_OF() { return new Date().toISOString().slice(0, 10); }

test("spam_and_floods_are_dropped_but_still_thanked", async () => {
  for (const [request, DB, why] of [
    [post({ oid: "012070", kind: "price", note: "hi" }, { origin: "https://evil.example" }), fakeDB(), "other site"],
    [post({ oid: "012070", kind: "price", note: "hi" }, { origin: null }), fakeDB(), "no Origin"],
    [post({ oid: "012070", kind: "price", note: "hi", website: "x" }), fakeDB(), "honeypot"],
    [post({ oid: "012070", kind: "price", note: "hi" }), fakeDB({ today: 5 }), "5 already today for this center"],
  ]) {
    const res = await onRequestPost({ request, env: { DB } });
    assert.equal(res.status, 200, why);
    assert.equal(DB.runs.length, 0, why);
  }
});

test("a_broken_database_still_answers_politely", async () => {
  const res = await onRequestPost({ request: post({ oid: "012070", kind: "price", note: "hi" }), env: { DB: fakeDB({ fail: true }) } });
  assert.equal(res.status, 200);
  const res2 = await onRequestPost({ request: post({ oid: "012070", kind: "price", note: "hi" }), env: {} });
  assert.equal(res2.status, 200);
});
