// "Report a wrong price" / "Is this your center? Send us your schedule" — a plain HTML form on center pages posts
// here (no JavaScript needed). The report waits in D1 for a person (scripts/reports.py, the daily digest); nothing on
// the site changes by itself. Stored: the center, what kind of report, what the visitor typed, the day. No IP, no
// user agent, no cookie. An email is kept only on a center's own schedule report, and is erased when it's resolved.
// Spam, floods and errors get the same thank-you page, so a bot learns nothing.

const KINDS = new Set(["price", "info", "closed", "schedule", "other"]);
const MAX_BODY = 4096, MAX_NOTE = 1000, MAX_URL = 500, MAX_EMAIL = 200;
const PER_CENTER_PER_DAY = 5, PER_DAY = 200;

const THANKS = {
  en: { title: "Thank you", body: "We got your report. A person reads every one before anything on the site changes.",
    back: "Back to the center" },
  es: { title: "Gracias", body: "Recibimos su reporte. Una persona lee cada uno antes de cambiar algo en el sitio.",
    back: "Volver al centro" },
};

function hostOf(url) {
  try { return new URL(url).host; } catch { return null; }
}

function str(v) {
  return typeof v === "string" ? v.trim() : "";
}

export function cleanReport(f, today) {
  if (!f || str(f.website)) return null; // honeypot: hidden from people, filled in by bots
  const oid = str(f.oid).toUpperCase(), kind = str(f.kind), note = str(f.note);
  if (!/^[0-9A-Z]{4,12}$/.test(oid) || !KINDS.has(kind) || note.length > MAX_NOTE) return null;
  let url = "", email = "";
  if (kind === "schedule") {
    const u = str(f.url);
    if (u && (u.length > MAX_URL || !/^https?:\/\/[^\s]+$/i.test(u))) return null;
    url = u;
    const e = str(f.email);
    if (e.length <= MAX_EMAIL && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e)) email = e;
  }
  if (!note && !url) return null;
  return { day: today, oid, kind, note, url, email, lang: f.lang === "es" ? "es" : "en" };
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function thanks(lang, oid) {
  const t = THANKS[lang] || THANKS.en;
  const slug = String(oid || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  const back = slug ? `${lang === "es" ? "/es/" : "/"}center/${slug}/` : lang === "es" ? "/es/state/" : "/";
  const html = `<!DOCTYPE html>
<html lang="${lang === "es" ? "es" : "en"}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>${esc(t.title)}</title><link rel="stylesheet" href="/styles.css"></head>
<body><main style="padding-top:2rem"><h1>${esc(t.title)}</h1><p>${esc(t.body)}</p><p><a class="btn primary" href="${esc(back)}">${esc(t.back)}</a></p></main></body></html>`;
  return new Response(html, { status: 200, headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" } });
}

const INSERT = "INSERT INTO reports (day, oid, kind, note, url, email, lang) VALUES (?, ?, ?, ?, ?, ?, ?)";

export async function onRequestPost({ request, env }) {
  let fields = {};
  try {
    if (Number(request.headers.get("Content-Length")) > MAX_BODY) return thanks("en");
    const text = await request.text();
    if (text.length > MAX_BODY) return thanks("en");
    fields = Object.fromEntries(new URLSearchParams(text));
    const lang = fields.lang === "es" ? "es" : "en";
    const origin = request.headers.get("Origin");
    if (!origin || hostOf(origin) !== new URL(request.url).host) return thanks(lang, fields.oid);
    const day = new Date().toISOString().slice(0, 10);
    const row = cleanReport(fields, day);
    if (!row) return thanks(lang, fields.oid);
    if (!env?.DB) { console.error("report: no DB binding"); return thanks(lang, row.oid); }
    const mine = await env.DB.prepare("SELECT COUNT(*) AS n FROM reports WHERE day = ? AND oid = ?").bind(day, row.oid).first();
    const all = await env.DB.prepare("SELECT COUNT(*) AS n FROM reports WHERE day = ?").bind(day).first();
    if ((mine?.n ?? 0) >= PER_CENTER_PER_DAY || (all?.n ?? 0) >= PER_DAY) return thanks(lang, row.oid);
    await env.DB.prepare(INSERT).bind(row.day, row.oid, row.kind, row.note, row.url, row.email, row.lang).run();
    return thanks(lang, row.oid);
  } catch (e) {
    console.error("report failed:", e?.message); // never show the visitor an error page for this
    return thanks(fields.lang === "es" ? "es" : "en", fields.oid);
  }
}
