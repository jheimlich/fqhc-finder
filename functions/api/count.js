// Anonymous usage counts: adds 1 to a daily counter. Stores no IP, no user agent, no cookie, no raw request.
// Every field is checked against a fixed list; anything else is stored as ''. Always answers 204.

const EVENTS = {
  search: ["zip3", "state", "found", "priced"],
  call: ["state"],
  directions: ["state"],
  website: ["state"],
  calculator: ["state"],
  view: ["lang"],
};
const STATES = new Set(("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM " +
  "NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC PR GU VI AS MP FM MH PW").split(" "));
const MAX_BODY = 1024;

function hostOf(url) {
  try { return new URL(url).host; } catch { return null; } // e.g. "Origin: null" from sandboxed frames
}

function count(n) {
  return Number.isInteger(n) && n >= 0 ? n : null;
}

const CHECK = {
  zip3: (v) => (typeof v === "string" && /^\d{3}$/.test(v) ? v : ""),
  state: (v) => (typeof v === "string" && STATES.has(v.toUpperCase()) ? v.toUpperCase() : ""),
  found: (v) => {
    if (v === "no_place") return "no_place";
    const n = count(v);
    return n === null ? "" : n === 0 ? "0" : n <= 2 ? "1-2" : n <= 9 ? "3-9" : "10+";
  },
  priced: (v) => { const n = count(v); return n === null ? "" : n === 0 ? "0" : "1+"; },
  lang: (v) => (v === "en" || v === "es" ? v : ""),
};

export function clean(body, today) {
  if (!body || typeof body !== "object" || Array.isArray(body) || !Object.hasOwn(EVENTS, body.e)) return null;
  const out = { day: today, event: body.e, zip3: "", state: "", found: "", priced: "", lang: "" };
  for (const f of EVENTS[body.e]) out[f] = CHECK[f](body[f]);
  return out;
}

const SQL = `INSERT INTO counts (day, event, zip3, state, found, priced, lang, n) VALUES (?, ?, ?, ?, ?, ?, ?, 1)
  ON CONFLICT (day, event, zip3, state, found, priced, lang) DO UPDATE SET n = n + 1`;

export async function onRequestPost({ request, env }) {
  const done = new Response(null, { status: 204 });
  try {
    const origin = request.headers.get("Origin");
    if (origin && hostOf(origin) !== new URL(request.url).host) return done;
    if (Number(request.headers.get("Content-Length")) > MAX_BODY) return done;
    const text = await request.text();
    if (text.length > MAX_BODY) return done;
    const row = clean(JSON.parse(text), new Date().toISOString().slice(0, 10));
    if (!row) return done;
    if (!env?.DB) { console.error("count: no DB binding"); return done; }
    await env.DB.prepare(SQL).bind(row.day, row.event, row.zip3, row.state, row.found, row.priced, row.lang).run();
  } catch (e) {
    console.error("count failed:", e?.message); // counting must never break anything for the visitor
  }
  return done;
}
