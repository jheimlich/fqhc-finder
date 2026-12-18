// Community Health Finder — no framework, no build step, no tracking (anonymous counts only, see functions/api/count.js).
// Data comes from static JSON produced by scripts/build_data.py.

const DATA = "data";
const PAGE = 20;
const $ = (s) => document.querySelector(s);

// Anonymous counts: an event name plus coarse fields (first 3 ZIP digits, state, how many centers were found).
// Never household size, income or location. Fire-and-forget; failures are ignored.
// ?nocount turns counting off in this browser (for the owner and test agents), ?count turns it back on.
// stored is localStorage "nocount". Returns whether counting is off and, if a param was used, the clean URL.
function countSwitch(href, stored) {
  const u = new URL(href);
  if (!u.searchParams.has("nocount") && !u.searchParams.has("count")) return { off: stored === "1", url: null };
  const off = u.searchParams.has("nocount");
  u.searchParams.delete("nocount");
  u.searchParams.delete("count");
  return { off, url: u.toString() };
}

let countingOff = false;
try {
  const sw = countSwitch(location.href, localStorage.getItem("nocount"));
  countingOff = sw.off;
  if (sw.url) {
    if (sw.off) localStorage.setItem("nocount", "1"); else localStorage.removeItem("nocount");
    history.replaceState(null, "", sw.url);
  }
} catch { /* storage blocked: keep counting on */ }

function countEvent(e, fields = {}) {
  try {
    if (countingOff) return;
    if (!navigator.sendBeacon) return;
    navigator.sendBeacon("/api/count", new Blob([JSON.stringify({ e, ...fields })], { type: "application/json" }));
  } catch { /* counting must never break the page */ }
}

/* ------------------------------------------------------------------ i18n */
const STRINGS = {
  en: {
    pageTitle: "Find a Community Health Center — low-cost care near you",
    skip: "Skip to results", brand: "Community Health Finder",
    headline: "Find a low-cost health center near you",
    lede: "Community health centers serve everyone — with or without insurance. Fees are based on your income.",
    qLabel: "ZIP code or city", qPlaceholder: "ZIP code or city, e.g. 37203 or Nashville, TN",
    find: "Find care", locate: "Use my location", within: "Within", hideSchool: "Hide school-only sites",
    list: "List", map: "Map", more: "Show more", call: "Call", directions: "Directions", website: "Website",
    whatTitle: "What is a community health center?",
    e1t: "No one is turned away", e1: "Federally Qualified Health Centers (FQHCs) must serve everyone, regardless of insurance or ability to pay.",
    e2t: "Fees based on income", e2: "Every center offers a sliding fee discount. If your income is at or below the federal poverty level, you pay only a small fee or nothing.",
    e3t: "More than a doctor", e3: "Most centers offer primary care, and many also offer dental, mental health, pharmacy, and help signing up for insurance.",
    tip: "Tip: call ahead. Ask about the “sliding fee scale” and what documents to bring (usually proof of income and household size).",
    source: "Data: U.S. Health Resources & Services Administration (HRSA), updated",
    notAffiliated: "Independent public-service project, not affiliated with HRSA.",
    emergency: "In an emergency, call 911. For crisis support, call or text 988.",
    browse: "Browse health centers by state",
    counting: "We count searches by area (first 3 digits of the ZIP) to see where people need care. We never store your income, your exact location, or anything that identifies you.",
    searching: "Searching…", locating: "Finding your location…",
    notFound: "We couldn't find that place. Try a 5-digit ZIP code, or a city like “Memphis, TN”.",
    geoFail: "We couldn't get your location. Type a ZIP code instead.",
    didYouMean: "Did you mean…",
    none: (r) => `No health centers within ${r} miles.`,
    nearestNote: (r) => `No health centers within ${r} miles. These are the closest — call to ask whether they offer phone or video visits.`,
    count: (n, place) => `${n} health center${n === 1 ? "" : "s"} near ${place}`,
    yourLocation: "your location", mi: (d) => `${d < 10 ? d.toFixed(1) : Math.round(d)} mi away`,
    b_school: "School-based — may serve students only", b_mobile: "Mobile unit", b_seasonal: "Seasonal",
    b_hospital: "Inside a hospital", b_shelter: "At a shelter — usually for residents only", b_colocated: "Shared location",
    b_lookalike: "FQHC Look-Alike", b_hours: (h) => `${h} hrs/week`,
    b_hoursFew: (h) => `Open only ${h} hrs/week — call first`,
    langSwitch: "Español", langSwitchLang: "es", reportLink: "Report a problem or send a fee schedule",
    radiusOpt: (n) => `${n} mi`, zoomIn: "Zoom in", zoomOut: "Zoom out", mapLabel: "Map of the health centers found",
    calcTitle: "What would I pay? (optional)",
    calcHelp: "Fees at community health centers depend on your household size and income. This stays on your device; it is never sent anywhere.",
    hhSize: "People in household", income: "Household income before taxes", per: "Per", month: "month", year: "year",
    calcGo: "See my costs", calcClear: "Clear my info", calcBad: "Enter your income as a number, like 24000.",
    pctLine: (p) => `Your income is about ${p}% of the federal poverty guideline.`,
    calcSearch: "Search for a ZIP code or city to see what you'd pay at each center.",
    calcPriced: (n, m) => `Your estimated prices are on ${n} of the ${m} centers below. For the others, ask about the sliding fee.`,
    calcNoneHere: (m) => `None of the ${m} centers below have posted prices yet. Ask each one about its sliding fee.`,
    g_nominal: "You likely qualify for the lowest fee: a small set fee, or free.",
    g_slide: "You likely qualify for a sliding-fee discount.",
    g_full: "You may pay the full fee, but you can't be turned away. Ask for the self-pay price before your visit, and about payment plans. If you recently lost insurance, you may qualify for lower-cost coverage; the center can help you sign up for free.",
    yourCost: "Your estimated cost here", fullCharge: "full charge", na: "ask the center",
    svc_medical: "Doctor visit", svc_dental: "Dental", svc_behavioral: "Mental health", svc_vision: "Eye care",
    svc_pharmacy: "Pharmacy", svc_lab: "Lab", svc_other: "Other",
    fromSchedule: (y) => `From the center's ${y} sliding fee schedule`, source: "Source", stale: "may be out of date",
    sourceFor: (n) => `Fee schedule source for ${n}`,
    confirm: "Confirm with the center; this is an estimate.",
    noSchedule: "We don't have this center's fee schedule yet. Ask about the “sliding fee scale.”",
    sv_label: "Services", sv_medical: "Medical", sv_dental: "Dental", sv_mental_health: "Mental health",
    sv_substance_use: "Substance use treatment", sv_vision: "Vision", sv_pharmacy: "On-site pharmacy",
    sv_note: "Offered somewhere in this organization; call to ask which locations.",
    sv_source: (y) => `From the center's ${y} report to HRSA.`,
    sv_unknown: "Services: not reported — call to ask.",
    pctOff: (a) => `${a}% off`, costPlus: (a) => `cost + $${a}`,
  },
  es: {
    pageTitle: "Encuentre un centro de salud comunitario — atención de bajo costo cerca de usted",
    skip: "Ir a los resultados", brand: "Buscador de Salud Comunitaria",
    headline: "Encuentre un centro de salud de bajo costo cerca de usted",
    lede: "Los centros de salud comunitarios atienden a todos, con o sin seguro. El costo depende de sus ingresos.",
    qLabel: "Código postal o ciudad", qPlaceholder: "Código postal o ciudad, ej. 37203 o Nashville, TN",
    find: "Buscar", locate: "Usar mi ubicación", within: "A menos de", hideSchool: "Ocultar sitios solo escolares",
    list: "Lista", map: "Mapa", more: "Ver más", call: "Llamar", directions: "Cómo llegar", website: "Sitio web",
    whatTitle: "¿Qué es un centro de salud comunitario?",
    e1t: "Nadie es rechazado", e1: "Los Centros de Salud Calificados Federalmente (FQHC) deben atender a todos, sin importar su seguro o capacidad de pago.",
    e2t: "Costo según sus ingresos", e2: "Todos los centros ofrecen descuentos según una escala móvil. Si sus ingresos están en o por debajo del nivel federal de pobreza, paga poco o nada.",
    e3t: "Más que un médico", e3: "La mayoría ofrece atención primaria, y muchos también ofrecen dental, salud mental, farmacia y ayuda para inscribirse en un seguro.",
    tip: "Consejo: llame antes. Pregunte por la “escala de tarifas móvil” y qué documentos llevar (normalmente comprobante de ingresos y tamaño del hogar).",
    source: "Datos: Administración de Recursos y Servicios de Salud de EE. UU. (HRSA), actualizados el",
    notAffiliated: "Proyecto independiente de servicio público, sin afiliación con HRSA.",
    emergency: "En una emergencia, llame al 911. Para apoyo en crisis, llame o envíe un texto al 988.",
    browse: "Ver centros de salud por estado",
    counting: "Contamos las búsquedas por zona (los 3 primeros dígitos del código postal) para saber dónde se necesita atención. Nunca guardamos sus ingresos, su ubicación exacta ni nada que lo identifique.",
    searching: "Buscando…", locating: "Buscando su ubicación…",
    notFound: "No encontramos ese lugar. Pruebe un código postal de 5 dígitos o una ciudad como “Memphis, TN”.",
    geoFail: "No pudimos obtener su ubicación. Escriba un código postal.",
    didYouMean: "¿Quiso decir…?",
    none: (r) => `No hay centros de salud a menos de ${r} millas.`,
    nearestNote: (r) => `No hay centros de salud a menos de ${r} millas. Estos son los más cercanos; llame para preguntar si ofrecen citas por teléfono o video.`,
    count: (n, place) => `${n} centro${n === 1 ? "" : "s"} de salud cerca de ${place}`,
    yourLocation: "su ubicación", mi: (d) => `a ${d < 10 ? d.toFixed(1) : Math.round(d)} millas`,
    b_school: "En una escuela — puede ser solo para estudiantes", b_mobile: "Unidad móvil", b_seasonal: "De temporada",
    b_hospital: "Dentro de un hospital", b_shelter: "En un refugio — normalmente solo para residentes", b_colocated: "Ubicación compartida",
    b_lookalike: "FQHC Look-Alike", b_hours: (h) => `${h} h/semana`,
    b_hoursFew: (h) => `Abierto solo ${h} h/semana — llame antes`,
    langSwitch: "English", langSwitchLang: "en", reportLink: "Reportar un error o enviar una escala de tarifas",
    radiusOpt: (n) => `${n} millas`, zoomIn: "Acercar", zoomOut: "Alejar", mapLabel: "Mapa de los centros de salud encontrados",
    calcTitle: "¿Cuánto pagaría? (opcional)",
    calcHelp: "El costo en los centros de salud comunitarios depende del tamaño de su hogar y sus ingresos. Esto se queda en su dispositivo; nunca se envía.",
    hhSize: "Personas en el hogar", income: "Ingresos del hogar antes de impuestos", per: "Por", month: "mes", year: "año",
    calcGo: "Ver mis costos", calcClear: "Borrar mis datos", calcBad: "Escriba sus ingresos como número, por ejemplo 24000.",
    pctLine: (p) => `Sus ingresos son aproximadamente el ${p}% de la guía federal de pobreza.`,
    calcSearch: "Busque un código postal o una ciudad para ver cuánto pagaría en cada centro.",
    calcPriced: (n, m) => `Sus precios estimados aparecen en ${n} de los ${m} centros de abajo. En los demás, pregunte por la escala móvil.`,
    calcNoneHere: (m) => `Ninguno de los ${m} centros de abajo ha publicado sus precios todavía. Pregunte en cada uno por la escala móvil.`,
    g_nominal: "Probablemente califica para la tarifa más baja: una tarifa pequeña fija, o gratis.",
    g_slide: "Probablemente califica para un descuento según la escala móvil.",
    g_full: "Puede que pague la tarifa completa, pero no lo pueden rechazar. Pregunte el precio sin seguro antes de su cita y por planes de pago. Si perdió su seguro hace poco, puede que califique para una cobertura de menor costo; el centro le puede ayudar a inscribirse gratis.",
    yourCost: "Su costo estimado aquí", fullCharge: "tarifa completa", na: "pregunte al centro",
    svc_medical: "Consulta médica", svc_dental: "Dental", svc_behavioral: "Salud mental", svc_vision: "Cuidado de la vista",
    svc_pharmacy: "Farmacia", svc_lab: "Laboratorio", svc_other: "Otro",
    fromSchedule: (y) => `Según la escala de tarifas ${y} del centro`, source: "Fuente", stale: "puede estar desactualizada",
    sourceFor: (n) => `Fuente de la escala de tarifas de ${n}`,
    confirm: "Confirme con el centro; esto es un estimado.",
    noSchedule: "Aún no tenemos la escala de tarifas de este centro. Pregunte por la “escala de tarifas móvil.”",
    sv_label: "Servicios", sv_medical: "Atención médica", sv_dental: "Dental", sv_mental_health: "Salud mental",
    sv_substance_use: "Tratamiento por uso de sustancias", sv_vision: "Visión", sv_pharmacy: "Farmacia en el centro",
    sv_note: "Se ofrecen en alguna clínica de esta organización; llame para preguntar en cuáles.",
    sv_source: (y) => `Según el informe de ${y} del centro a HRSA.`,
    sv_unknown: "Servicios: no informados — llame para preguntar.",
    pctOff: (a) => `${a}% de descuento`, costPlus: (a) => `costo + $${a}`,
  },
};
// ?lang=es / ?lang=en come from the Spanish / English state/city/center pages (scripts/build_pages.py). Remember it, then drop it
// from the URL so the language button wins afterwards.
function langFromURL(href) {
  const u = new URL(href);
  const lang = u.searchParams.get("lang");
  u.searchParams.delete("lang");
  return { lang, url: u.toString() };
}
const fromURL = langFromURL(location.href);
if (fromURL.lang) {
  if (STRINGS[fromURL.lang]) localStorage.setItem("lang", fromURL.lang);
  history.replaceState(null, "", fromURL.url);
}
let lang = localStorage.getItem("lang") || (navigator.language || "en").slice(0, 2);
if (!STRINGS[lang]) lang = "en";
const t = (k, ...a) => { const v = STRINGS[lang][k] ?? STRINGS.en[k]; return typeof v === "function" ? v(...a) : v; };

// Spanish keeps ?lang=es in the address, so a link someone copies opens in Spanish; English needs no parameter.
function langURL(href, lang) {
  return setParam(href, "lang", lang === "es" ? "es" : null);
}

function browseHref(lang) {
  return lang === "es" ? "/es/state/" : "/state/";
}

function applyLang() {
  document.documentElement.lang = lang;
  document.title = t("pageTitle");
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  const b = $("#lang"); b.textContent = t("langSwitch"); b.lang = t("langSwitchLang");
  $("#browse").href = browseHref(lang);
  document.querySelectorAll("#radius option").forEach((o) => { o.textContent = t("radiusOpt", o.value); });
  history.replaceState(null, "", langURL(location.href, lang));
  mapLang();
  if (fpg) showCalcResult();
  if (state.results) render(false);
}

/* ------------------------------------------------------------------ data */
const cache = new Map();
async function getJSON(path) {
  if (!cache.has(path)) {
    cache.set(path, fetch(`${DATA}/${path}`).then((r) => (r.ok ? r.json() : null)).catch(() => null));
  }
  return cache.get(path);
}
let meta, cities, pricing = {}, fpg, services = null;

/* ------------------------------------------------------------------ services offered (UDS) */
const SERVICE_ORDER = ["medical", "dental", "mental_health", "substance_use", "vision", "pharmacy"];

// null when services.json didn't load (hide the line); withheld, empty and unknown all read "not reported".
function servicesText(svc, oid) {
  if (!svc) return null;
  const have = svc.orgs?.[oid];
  if (!have || !have.length) return t("sv_unknown");
  const names = SERVICE_ORDER.filter((k) => have.includes(k)).map((k) => t(`sv_${k}`)).join(" · ");
  return `${t("sv_label")}: ${names}. ${t("sv_note")}${svc.year ? ` ${t("sv_source", svc.year)}` : ""}`;
}


/* ------------------------------------------------------------------ sliding fee calculator */
// Household info stays in sessionStorage (this tab only) and is never put in the URL or sent anywhere.
let household = JSON.parse(sessionStorage.getItem("household") || "null");

function povertyLine(size, st) {
  const year = Object.keys(fpg).filter((k) => /^\d{4}$/.test(k)).sort().pop();
  const g = fpg[year][st === "AK" || st === "HI" ? st : "contiguous"];
  return g.base + g.per_person * (size - 1);
}
const fpgPct = (st) => household && fpg ? Math.round((household.income / povertyLine(household.size, st)) * 100) : null;
const guidanceKey = (p) => (p <= 100 ? "g_nominal" : p <= 200 ? "g_slide" : "g_full");

function fmtFee(type, a) {
  if (a === null || a === undefined) return t("na");
  if (type === "percent_discount") return a === 0 ? t("fullCharge") : t("pctOff", a);
  if (type === "cost_plus") return t("costPlus", a);
  return `$${Number.isInteger(a) ? a : a.toFixed(2)}`;
}

// A row may change type across income levels (e.g. a $30 nominal fee, then % off); `types` says which.
function levelType(f, i) {
  return f.types ? f.types[i] : f.type;
}

function feeAt(f, tier) {
  return tier === -1 ? t("fullCharge") : fmtFee(levelType(f, tier), f.amounts[tier]);
}

// A site whose name says dental and not medical ("Northside Dental Clinic"). Same rule as dental_only in build_pages.py.
function dentalOnly(name) {
  return /\bdent(al|ist|istry)\b/i.test(name || "") && !/\bmedical\b/i.test(name || "");
}

// The fee rows a card shows. A dental-only site gets its dental row first, or an "ask the center" row
// (amounts null) when the schedule has none, so dental is never silently missing.
function cardFees(sched, name) {
  const fees = sched.fees.filter((f) => f.primary);
  if (!dentalOnly(name)) return fees;
  const dental = fees.filter((f) => f.service === "dental");
  return [...(dental.length ? dental : [{ service: "dental", amounts: null }]), ...fees.filter((f) => f.service !== "dental")];
}

function priceBlock(el, s) {
  const box = el.querySelector(".price");
  const pct = fpgPct(s.s);
  if (pct === null) { box.hidden = true; return; }
  box.hidden = false;
  const sched = pricing[s.oid];
  if (!sched) {
    box.className = "price";
    box.textContent = `${t(guidanceKey(pct))} ${t("noSchedule")}`;
    return;
  }
  box.className = "price known";
  const tier = sched.tiers.findIndex((max) => pct <= max);
  const title = document.createElement("strong");
  title.textContent = t("yourCost");
  const ul = document.createElement("ul");
  for (const f of cardFees(sched, s.n)) {
    const li = document.createElement("li");
    li.textContent = `${t(`svc_${f.service}`)}: ${f.amounts ? feeAt(f, tier) : t("na")}`;
    ul.append(li);
  }
  const fine = document.createElement("p");
  fine.className = "fine";
  const a = Object.assign(document.createElement("a"), { href: sched.source, target: "_blank", rel: "noopener", textContent: t("source") });
  a.setAttribute("aria-label", t("sourceFor", s.n));
  fine.append(`${t("fromSchedule", sched.fpg_year)}${sched.stale ? ` (${t("stale")})` : ""} · `, a, `. ${t("confirm")}`);
  box.replaceChildren(title, ul, fine);
  if (tier === -1) {
    // Above the last level: the card says "full charge", so it also says what to do about it.
    box.insertBefore(Object.assign(document.createElement("p"), { className: "over", textContent: t("g_full") }), fine);
  }
}

// "Clear my info" shows only when there is something to clear: a saved household or a typed income.
function showClear(household, incomeText) {
  return !!household || incomeText.trim() !== "";
}

function updateClear() {
  $("#calc-clear").hidden = !showClear(household, $("#income").value);
}

// "Clear my info" (or submitting an empty income): forget the household and drop the price blocks.
function clearHousehold() {
  household = null;
  sessionStorage.removeItem("household");
  $("#calc-form").reset();
  updateClear();
  showCalcResult();
  if (state.results) render(false);
}

// Whose poverty line the summary uses: the nearest result's state, else the searched city's, else "" (lower 48).
function calcState(origin, results) {
  return results?.[0]?.s || origin?.label?.match(/,\s*([A-Z]{2})$/)?.[1] || "";
}

// What the calculator answer says next: search first, or where the prices are. [string key, ...args] for t().
function calcNext(results, pricing) {
  if (!results) return ["calcSearch"];
  const n = results.filter((s) => pricing[s.oid]).length;
  return n ? ["calcPriced", n, results.length] : ["calcNoneHere", results.length];
}

function showCalcResult() {
  const out = $("#calc-result");
  if (!household) { out.textContent = ""; return; }
  const p = fpgPct(calcState(state.origin, state.results));
  out.innerHTML = "";
  const span = Object.assign(document.createElement("span"), { className: "pct", textContent: t("pctLine", p) });
  out.append(span, " ", t(guidanceKey(p)), " ", t(...calcNext(state.results, pricing)));
}

async function geocode(q) {
  q = q.trim();
  const zip = q.match(/^\d{5}/)?.[0];
  if (zip) {
    const shard = await getJSON(`zips/${zip.slice(0, 3)}.json`);
    const pt = shard?.[zip];
    return pt ? { lat: pt[0], lon: pt[1], label: zip } : null;
  }
  const { all, keys } = await placeIndex(q);
  const m = matchCity(keys, q);
  if (!m) {
    const near = typoCities(keys, q);
    return near.length ? { choices: near } : null;
  }
  if (m.choices) return { choices: m.choices };
  return { lat: all[m.hit][0], lon: all[m.hit][1], label: placeLabel(m.hit, q) };
}

// Census places for the query's first letter: towns with no health center (McAllen, TX). {} when none or offline.
async function placesFor(q) {
  const c = normPlace(q)[0];
  return c && /[a-z]/.test(c) ? (await getJSON(`places/${c}.json`)) || {} : {};
}

// Health-center cities plus the query's Census places, as one sorted index; a center city wins a shared key.
async function placeIndex(q) {
  cities ??= await getJSON("cities.json");
  const all = { ...(await placesFor(q)), ...(cities || {}) };
  return { all, keys: Object.keys(all).sort() };
}

// The "City, ST" key, with the accents the user typed when HRSA's spelling has none ("Cañon City" → "Cañon City, CO",
// not "Canon City, CO"). Only when the typed city is the key's city letter for letter; never removes accents.
function placeLabel(key, q) {
  const i = key.lastIndexOf(",");
  const city = [...(i < 0 ? key : key.slice(0, i))], rest = i < 0 ? "" : key.slice(i);
  const typed = [...q.normalize("NFC").replace(/,.*$/, "").trim().replace(/\s+/g, " ")];
  if (typed.length !== city.length) return key;
  const fold = (c) => c.normalize("NFD")[0].toLowerCase();
  let out = "";
  for (let j = 0; j < city.length; j++) {
    const k = city[j], u = typed[j];
    if (fold(k) !== fold(u)) return key;
    const accented = u.normalize("NFD").length > 1 && k.normalize("NFD").length === 1;
    out += accented ? (k === k.toUpperCase() ? u.toUpperCase() : u.toLowerCase()) : k;
  }
  return out + rest;
}

// Lowercase, accents folded, only letters, commas and single spaces.
function normPlace(s) {
  return s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/[^a-z, ]/g, "").replace(/\s+/g, " ").trim();
}

// A "City, ST" key for the query: { hit }, { choices } (for "Did you mean…"), or null.
// "City, ST" (or "City ST") works as before. A bare name prefers exact city names over prefix matches,
// and asks when several cities match, so "Springfield" doesn't jump to Springfield Gardens, NY.
function matchCity(keys, q) {
  const nq = normPlace(q);
  if (!/[a-z]/.test(nq)) return null; // "1234" or ", " would match a blank city name
  const hit = keys.find((k) => normPlace(k) === nq)
    || keys.find((k) => normPlace(k).replace(",", "") === nq.replace(",", ""));
  if (hit) return { hit };
  if (nq.includes(",")) {
    const pre = keys.find((k) => normPlace(k).startsWith(nq));
    return pre ? { hit: pre } : null;
  }
  const cityName = (k) => normPlace(k.replace(/,[^,]*$/, ""));
  const exact = keys.filter((k) => cityName(k) === nq);
  const pool = exact.length ? exact : keys.filter((k) => normPlace(k).startsWith(nq));
  if (!pool.length) return null;
  // Every same-named city is offered (12 Springfields); prefix-only guesses stay at 8.
  return pool.length === 1 ? { hit: pool[0] } : { choices: pool.slice(0, exact.length ? 20 : 8) };
}

// Autocomplete: up to 10 "City, ST" keys for what's typed so far (2+ letters, not a ZIP).
// Keys that start with it come first, then keys with a word that starts with it ("nash" → North Nashville, TN).
function citySuggest(keys, v) {
  const nv = normPlace(v);
  if (nv.length < 2 || /^\d/.test(v.trim())) return [];
  const starts = [], words = [];
  for (const k of keys) {
    const nk = normPlace(k);
    if (nk.startsWith(nv)) starts.push(k);
    else if (nk.includes(` ${nv}`)) words.push(k);
  }
  return starts.concat(words).slice(0, 10);
}

// Levenshtein distance: how many single-letter edits turn a into b.
function editDistance(a, b) {
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    for (let j = 1; j <= b.length; j++)
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    prev = cur;
  }
  return prev[b.length];
}

// Typo guesses for "Did you mean…" when nothing matched ("Nashvile" → Nashville, TN): city names within
// 2 edits (1 for names of 5 letters or fewer), closest first, at most 8. "City, ST" or "City ST" narrows the state.
function typoCities(keys, q) {
  let city = normPlace(q), st = "";
  const m = city.match(/^(.*?),? ([a-z]{2})$/);
  if (m && keys.some((k) => k.endsWith(`, ${m[2].toUpperCase()}`))) [city, st] = [m[1], m[2].toUpperCase()];
  city = city.replace(/,/g, "").trim();
  if (city.length < 4) return [];
  const max = city.length <= 5 ? 1 : 2;
  const found = [];
  for (const k of keys) {
    if (st && !k.endsWith(`, ${st}`)) continue;
    const name = normPlace(k.replace(/,[^,]*$/, ""));
    if (Math.abs(name.length - city.length) > max) continue;
    const d = editDistance(city, name);
    if (d <= max) found.push([d, k]);
  }
  return found.sort((a, b) => a[0] - b[0] || (a[1] < b[1] ? -1 : 1)).slice(0, 8).map((f) => f[1]);
}

// "Did you mean…": one button per "City, ST"; a click runs that search.
function showChoices(choices) {
  const box = $("#choices");
  box.replaceChildren(...choices.map((c) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn chip";
    b.textContent = c;
    b.addEventListener("click", () => { $("#q").value = c; searchText(c); });
    return b;
  }));
  box.hidden = false;
}

function milesBetween(a, b, c, d) {
  const R = 3958.8, rad = Math.PI / 180;
  const dLat = (c - a) * rad, dLon = (d - b) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a * rad) * Math.cos(c * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

async function sitesNear(lat, lon, radius) {
  const dLat = radius / 69, dLon = radius / (69 * Math.max(Math.cos(lat * Math.PI / 180), 0.2));
  const known = new Set(meta.cells);
  const keys = [];
  for (let y = Math.floor(lat - dLat); y <= Math.floor(lat + dLat); y++)
    for (let x = Math.floor(lon - dLon); x <= Math.floor(lon + dLon); x++)
      if (known.has(`${y}_${x}`)) keys.push(`${y}_${x}`);
  const cells = await Promise.all(keys.map((k) => getJSON(`cells/${k}.json`)));
  return cells.flat().filter(Boolean)
    .map((s) => ({ ...s, d: milesBetween(lat, lon, s.y, s.x) }))
    .filter((s) => s.d <= radius)
    .sort((a, b) => a.d - b.d);
}

/* ------------------------------------------------------------------ state */
// The map shows with every search unless the visitor hid it earlier in this tab.
function initialView(stored) {
  return stored === "list" ? "list" : "map";
}

const state = { results: null, shown: PAGE, origin: null, view: initialView(sessionStorage.getItem("view")) };

async function run(origin, isNewSearch = false) {
  const radius = +$("#radius").value;
  $("#choices").hidden = true;
  setStatus(t("searching"));
  let all = await sitesNear(origin.lat, origin.lon, radius);
  state.nearest = false;
  if (!all.length) {
    // Nothing within the largest distance (rural Nevada): show the closest centers, however far, never a dead end.
    all = await nearestSites(origin.lat, origin.lon);
    state.nearest = all.length > 0;
  }
  state.origin = origin;
  state.all = all;
  state.radius = radius;
  state.shown = PAGE;
  filter();
  render(true);
  if (fpg) showCalcResult(); // the poverty line depends on the state (Alaska and Hawaii differ)
  if (isNewSearch) {
    // Always measured within 25 miles, whatever radius the visitor picked, so areas compare fairly.
    const near = state.nearest ? [] : radius >= COUNT_RADIUS ? all : await sitesNear(origin.lat, origin.lon, COUNT_RADIUS).catch(() => null);
    if (near) countEvent("search", searchCountFields(origin, near, pricing));
  }
}

const COUNT_RADIUS = 25;

// The 3 closest sites when none are within the chosen distance: widen to 100, 250, then 500 miles.
async function nearestSites(lat, lon) {
  let got = [];
  for (const r of [100, 250, 500]) {
    got = await sitesNear(lat, lon, r);
    if (got.length >= 3) break;
  }
  return got.slice(0, 3);
}
// The searched city's state, else (ZIP or near-me) the nearest center's state.
function searchState(origin, sites) {
  return origin?.label?.match(/,\s*([A-Z]{2})$/)?.[1] ?? sites?.[0]?.s ?? "";
}

function searchCountFields(origin, sites, pricing) {
  const near = sites.filter((s) => s.d <= 25);
  return {
    zip3: /^\d{5}$/.test(origin.label) ? origin.label.slice(0, 3) : undefined,
    state: searchState(origin, sites),
    found: near.length,
    priced: near.filter((s) => pricing[s.oid]).length,
  };
}


// Shelter clinics usually serve residents only, and a site open a few hours a week is easy to miss: both get a warning
// badge and rank as if this many miles farther. The distance shown stays the real one.
const LIMITED_HOURS = 20, LIMITED_PENALTY_MI = 5;

function isLimited(s) {
  return Boolean(s.f?.includes("shelter") || (s.h > 0 && s.h < LIMITED_HOURS));
}

function rankSites(sites) {
  const key = (s) => s.d + (isLimited(s) ? LIMITED_PENALTY_MI : 0);
  return [...sites].sort((a, b) => key(a) - key(b));
}

function filter() {
  const hideSchool = $("#hideSchool").checked;
  state.results = rankSites(state.all.filter((s) => !(hideSchool && s.f?.includes("school"))));
}

function setStatus(msg, error = false) {
  const el = $("#status");
  el.textContent = msg || "";
  el.classList.toggle("error", error);
}

// With the calculator open, the message sits below the fold: bring it into view (#status is a live region).
function revealStatus() {
  $("#status").scrollIntoView({ block: "nearest" });
}

function render(focus) {
  const { results, origin } = state;
  const head = $(".results-head");
  const list = $("#list");
  list.replaceChildren();
  if (!results.length) {
    clearResultsView();
    setStatus(t("none", state.radius));
    if (focus) revealStatus();
    updateMap();
    return;
  }
  setStatus(state.nearest ? t("nearestNote", state.radius) : "");
  head.hidden = false;
  $("#map").hidden = !mapShown(state.view, results);
  const place = origin.label === "__me__" ? t("yourLocation") : origin.label;
  $("#results-heading").textContent = t("count", results.length, place);

  const tpl = $("#card-tpl");
  for (const s of results.slice(0, state.shown)) list.append(card(tpl, s));
  $("#more").hidden = state.shown >= results.length;
  applyStaticLabels(list);
  updateMap();
  if (focus) $("#results").focus({ preventScroll: false });
}

function applyStaticLabels(root) {
  root.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
}

// "1 Main St, Kolonia, FM 96941", with blank parts left out (never ", , FM").
function addrText(s) {
  return [s.a, s.c, `${s.s || ""} ${s.z || ""}`].map((p) => (p || "").trim()).filter(Boolean).join(", ");
}

function dirURL(s) {
  return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(addrText(s))}`;
}

// The organization's page (all its sites and the full fee table), as scripts/build_pages.py names it:
// center/<slugified oid>/, under /es/ in Spanish.
function centerHref(oid, lang) {
  const slug = String(oid).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  return `${lang === "es" ? "/es/" : "/"}center/${slug}/`;
}

function card(tpl, s) {
  const el = tpl.content.firstElementChild.cloneNode(true);
  el.querySelector(".dist").textContent = t("mi", s.d);
  const name = el.querySelector(".name a");
  name.textContent = s.n;
  name.href = centerHref(s.oid, lang);
  const rl = el.querySelector(".report-link a");
  rl.textContent = t("reportLink");
  rl.href = `${centerHref(s.oid, lang)}#report`;
  const org = el.querySelector(".org");
  if (s.o && s.o.toLowerCase() !== s.n.toLowerCase()) org.textContent = s.o; else org.remove();
  el.querySelector(".addr").textContent = addrText(s);

  const badges = el.querySelector(".badges");
  for (const f of s.f || []) {
    if (f === "approx") continue;
    const li = document.createElement("li");
    li.textContent = t(`b_${f}`);
    if (f === "school" || f === "mobile" || f === "seasonal" || f === "shelter") li.className = "warn";
    badges.append(li);
  }
  if (s.h) {
    const li = document.createElement("li"), few = isLimited(s) && s.h < LIMITED_HOURS;
    li.textContent = t(few ? "b_hoursFew" : "b_hours", s.h);
    if (few) li.className = "warn";
    badges.append(li);
  }
  if (!badges.children.length) badges.remove();
  const sv = el.querySelector(".services"), svText = servicesText(services, s.oid);
  if (svText === null) sv.remove(); else { sv.textContent = svText; sv.hidden = false; }
  priceBlock(el, s);

  const call = el.querySelector(".call");
  if (s.p) { call.href = `tel:${s.p.replace(/\D/g, "")}`; call.setAttribute("aria-label", `${t("call")} ${s.n}, ${s.p}`); call.querySelector("span").after(` ${s.p}`); }
  else call.remove();
  const dir = el.querySelector(".dir");
  dir.href = dirURL(s);
  dir.setAttribute("aria-label", `${t("directions")} — ${s.n}`);
  const web = el.querySelector(".web");
  if (s.w) { web.href = s.w; web.setAttribute("aria-label", `${t("website")} — ${s.n}`); } else web.remove();
  for (const [sel, e] of [[".call", "call"], [".dir", "directions"], [".web", "website"]])
    el.querySelector(sel)?.addEventListener("click", () => countEvent(e, { state: s.s }));
  return el;
}

/* ------------------------------------------------------------------ map (lazy-loaded Leaflet) */
let L, map, layer, zoomCtl;

// Leaflet's zoom buttons are English unless given titles; redo them (and the map's label) when the language changes.
function mapLang() {
  $("#map").setAttribute("aria-label", t("mapLabel"));
  if (!map) return;
  zoomCtl?.remove();
  zoomCtl = L.control.zoom({ zoomInTitle: t("zoomIn"), zoomOutTitle: t("zoomOut") }).addTo(map);
}
async function ensureLeaflet() {
  if (L) return;
  const css = document.createElement("link");
  css.rel = "stylesheet";
  css.href = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
  css.integrity = "sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=";
  css.crossOrigin = "";
  document.head.append(css);
  await new Promise((res, rej) => {
    const s = document.createElement("script");
    s.src = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";
    s.integrity = "sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=";
    s.crossOrigin = "";
    s.onload = res; s.onerror = rej;
    document.head.append(s);
  });
  L = window.L;
}

// The links in a map popup: Call (when there is a phone) and Directions, the same URLs as the card's.
function popupLinks(s) {
  const links = [];
  if (s.p) links.push({ kind: "call", href: `tel:${s.p.replace(/\D/g, "")}`, text: `${t("call")} ${s.p}` });
  links.push({ kind: "directions", href: dirURL(s), text: t("directions") });
  return links;
}

async function updateMap() {
  if (state.view !== "map" || !state.results?.length) return;
  await ensureLeaflet();
  if (!map) {
    map = L.map("map", { scrollWheelZoom: false, zoomControl: false });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);
  }
  mapLang();
  layer?.remove();
  layer = L.layerGroup().addTo(map);
  const pts = [];
  // Every result, not just the cards shown so far.
  for (const s of state.results) {
    const m = L.circleMarker([s.y, s.x], { radius: 8, color: "#0d4f4a", fillColor: "#d9622b", fillOpacity: .9, weight: 2 });
    const pop = document.createElement("div");
    pop.innerHTML = "<strong></strong><br><span></span>";
    pop.querySelector("strong").textContent = s.n;
    pop.querySelector("span").textContent = [s.a, s.c].filter((p) => p && p.trim()).join(", ");
    for (const l of popupLinks(s)) {
      const a = Object.assign(document.createElement("a"), { href: l.href, textContent: l.text });
      if (l.kind === "directions") Object.assign(a, { target: "_blank", rel: "noopener" });
      a.addEventListener("click", () => countEvent(l.kind, { state: s.s }));
      pop.append(document.createElement("br"), a);
    }
    m.bindPopup(pop).addTo(layer);
    pts.push([s.y, s.x]);
  }
  L.circle([state.origin.lat, state.origin.lon], { radius: state.radius * 1609.34, color: "#0d4f4a", weight: 1, fillOpacity: .04, interactive: false }).addTo(layer);
  L.circleMarker([state.origin.lat, state.origin.lon], { radius: 6, color: "#17221f", fillColor: "#fff", fillOpacity: 1, weight: 3 }).addTo(layer);
  map.invalidateSize();
  map.fitBounds(mapBounds(state.origin, state.radius, pts), { padding: [20, 20], maxZoom: 14 });
}

// [[south, west], [north, east]] covering the search circle and every result, so a wider distance zooms out.
function mapBounds(origin, radiusMi, pts) {
  const dLat = radiusMi / 69, dLon = radiusMi / (69 * Math.max(Math.cos(origin.lat * Math.PI / 180), 0.2));
  let s = origin.lat - dLat, n = origin.lat + dLat, w = origin.lon - dLon, e = origin.lon + dLon;
  for (const [y, x] of pts) { s = Math.min(s, y); n = Math.max(n, y); w = Math.min(w, x); e = Math.max(e, x); }
  return [[s, w], [n, e]];
}

// The map shows only in map view, and only when there are results to put on it (never a stale map).
function mapShown(view, results) {
  return view === "map" && !!results?.length;
}

function setView(v) {
  state.view = v;
  sessionStorage.setItem("view", v);
  $("#view-list").setAttribute("aria-pressed", v === "list");
  $("#view-map").setAttribute("aria-pressed", v === "map");
  $("#map").hidden = !mapShown(v, state.results);
  updateMap();
}

/* ------------------------------------------------------------------ URL state (shareable searches) */
// The URL with one search param set, or deleted when v is null.
function setParam(href, k, v) {
  const u = new URL(href);
  if (v === null) u.searchParams.delete(k); else u.searchParams.set(k, v);
  return u.toString();
}

function pushURL(q) {
  history.replaceState(null, "", setParam(setParam(location.href, "q", q), "r", $("#radius").value));
}

// Empty the results area (heading, list, "Show more", map markers).
function clearResultsView() {
  $(".results-head").hidden = true;
  $("#results-heading").textContent = "";
  $("#list").replaceChildren();
  $("#more").hidden = true;
  $("#map").hidden = true;
  layer?.remove();
}

// A failed search forgets the previous one, so nothing (Show more, language, radius) can bring it back.
function clearResults() {
  state.results = null;
  state.all = null;
  state.origin = null;
  state.shown = PAGE;
  clearResultsView();
  history.replaceState(null, "", setParam(location.href, "q", null));
}

async function searchText(q) {
  $("#choices").hidden = true;
  setStatus(t("searching"));
  const origin = await geocode(q);
  if (origin?.choices) {
    clearResults();
    setStatus(t("didYouMean"));
    showChoices(origin.choices);
    revealStatus();
    return;
  }
  if (!origin) {
    const zip = q.trim().match(/^\d{5}/)?.[0];
    countEvent("search", { found: "no_place", zip3: zip ? zip.slice(0, 3) : undefined });
    clearResults();
    setStatus(t("notFound"), true);
    revealStatus();
    return;
  }
  pushURL(q);
  await run(origin, true);
}

/* ------------------------------------------------------------------ wire up */
async function init() {
  applyLang();
  countEvent("view", { lang });
  [meta, pricing, fpg, services] = await Promise.all([getJSON("meta.json"), getJSON("pricing.json"), getJSON("fpg.json"),
    getJSON("services.json")]);
  pricing ||= {};
  if (meta) $("#built").textContent = new Date(meta.built).toLocaleDateString(lang, { dateStyle: "medium" });

  if (household) {
    $("#hh").value = String(household.size);
    $("#income").value = household.income.toLocaleString("en-US");
    $("#calc").open = true;
    showCalcResult();
  }
  $("#calc-form").addEventListener("submit", (e) => {
    e.preventDefault();
    if (!$("#income").value.trim()) { clearHousehold(); return; }
    const amount = parseFloat($("#income").value.replace(/[^0-9.]/g, ""));
    if (!Number.isFinite(amount) || amount < 0) { $("#calc-result").textContent = t("calcBad"); return; }
    household = { size: +$("#hh").value, income: Math.round(amount * +$("#period").value) };
    sessionStorage.setItem("household", JSON.stringify(household));
    countEvent("calculator", { state: searchState(state.origin, state.all) });
    showCalcResult();
    updateClear();
    if (state.results) render(false);
    if (!state.results && $("#q").value.trim()) searchText($("#q").value);
    $("#calc-result").scrollIntoView({ block: "nearest" });
  });

  $("#calc-clear").addEventListener("click", clearHousehold);
  $("#income").addEventListener("input", () => { updateClear(); $("#calc-result").textContent = ""; });
  updateClear();
  $("#search").addEventListener("submit", (e) => { e.preventDefault(); searchText($("#q").value); });
  $("#radius").addEventListener("change", () => { history.replaceState(null, "", setParam(location.href, "r", $("#radius").value)); if (state.origin) run(state.origin); });
  $("#hideSchool").addEventListener("change", () => { if (state.all) { filter(); render(false); } });
  $("#more").addEventListener("click", () => { if (!state.results) return; state.shown += PAGE; render(false); });
  $("#view-list").addEventListener("click", () => setView("list"));
  $("#view-map").addEventListener("click", () => setView("map"));
  setView(state.view); // the toggle shows a choice remembered from earlier in this tab
  $("#lang").addEventListener("click", () => {
    lang = lang === "en" ? "es" : "en";
    localStorage.setItem("lang", lang);
    applyLang();
  });
  $("#locate").addEventListener("click", () => {
    if (!navigator.geolocation) return setStatus(t("geoFail"), true);
    setStatus(t("locating"));
    navigator.geolocation.getCurrentPosition(
      (p) => run({ lat: p.coords.latitude, lon: p.coords.longitude, label: "__me__" }, true),
      () => setStatus(t("geoFail"), true),
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 600000 },
    );
  });

  // City suggestions as the user types; picking one runs the search.
  $("#q").addEventListener("input", async (e) => {
    const v = e.target.value;
    if (normPlace(v).length < 2 || /^\d/.test(v.trim())) { $("#city-list").replaceChildren(); return; }
    const { all, keys } = await placeIndex(v);
    if (!keys.length) return;
    if (all[v] && (e.inputType === "insertReplacementText" || e.inputType === undefined)) {
      $("#city-list").replaceChildren();
      searchText(v);
      return;
    }
    const opts = citySuggest(keys, v);
    $("#city-list").replaceChildren(...opts.map((o) => Object.assign(document.createElement("option"), { value: o })));
  }, { passive: true });

  const params = new URLSearchParams(location.search);
  if (params.get("r")) $("#radius").value = params.get("r");
  if (params.get("q")) { $("#q").value = params.get("q"); searchText(params.get("q")); }
}

init();
