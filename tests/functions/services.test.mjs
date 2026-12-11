import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// app.js is a browser script, not a module: load the strings and servicesText from it.
const src = readFileSync(new URL("../../public/app.js", import.meta.url), "utf8");
const grab = (name) => {
  const m = src.match(new RegExp(`function ${name}\\([\\s\\S]*?\\n}\\n`));
  assert.ok(m, `${name} not found in public/app.js`);
  return m[0];
};
const strings = src.match(/const STRINGS = \{[\s\S]*?\n\};\n/)[0];
const load = (lang) => new Function(
  `${strings} const lang = ${JSON.stringify(lang)};
   const t = (k, ...a) => { const v = STRINGS[lang][k] ?? STRINGS.en[k]; return typeof v === "function" ? v(...a) : v; };
   ${src.match(/const SERVICE_ORDER = [^\n]*\n/)[0]}${grab("servicesText")}; return { servicesText };`)();

const SVC = { year: 2025, orgs: { A: ["dental", "medical"], W: null, E: [] } };

test("lists_in_fixed_order", () => {
  const s = load("en").servicesText(SVC, "A");
  assert.ok(s.startsWith("Services: Medical · Dental"), s);
  assert.ok(s.includes("call to ask which locations"), s);
  assert.ok(s.includes("2025 report to HRSA"), s);
});

test("unknown_variants", () => {
  const { servicesText } = load("en");
  for (const oid of ["W", "E", "missing"]) assert.equal(servicesText(SVC, oid), "Services: not reported — call to ask.");
});

test("spanish", () => {
  const { servicesText } = load("es");
  assert.ok(servicesText(SVC, "A").startsWith("Servicios: Atención médica · Dental"));
  assert.equal(servicesText(SVC, "W"), "Servicios: no informados — llame para preguntar.");
});

test("file_missing_hides", () => {
  assert.equal(load("en").servicesText(null, "A"), null);
});

test("names_are_unambiguous", () => {
  const svc = { year: 2025, orgs: { A: ["substance_use", "pharmacy"] } };
  assert.ok(load("en").servicesText(svc, "A").startsWith("Services: Substance use treatment · On-site pharmacy"));
  assert.ok(load("es").servicesText(svc, "A").startsWith("Servicios: Tratamiento por uso de sustancias · Farmacia en el centro"));
});
