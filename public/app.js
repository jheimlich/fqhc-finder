// Community Health Finder — no framework, no build step, no tracking.
// Data comes from static JSON produced by scripts/build_data.py.

const DATA = "data";
const PAGE = 20;
const $ = (s) => document.querySelector(s);

/* ------------------------------------------------------------------ i18n */
const STRINGS = {
  en: {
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
    searching: "Searching…", locating: "Finding your location…",
    notFound: "We couldn't find that place. Try a 5-digit ZIP code, or a city like “Memphis, TN”.",
    geoFail: "We couldn't get your location. Type a ZIP code instead.",
    none: (r) => `No health centers within ${r} miles. Try a larger distance.`,
    count: (n, place) => `${n} health center${n === 1 ? "" : "s"} near ${place}`,
    yourLocation: "your location", mi: (d) => `${d < 10 ? d.toFixed(1) : Math.round(d)} mi away`,
    b_school: "School-based — may serve students only", b_mobile: "Mobile unit", b_seasonal: "Seasonal",
    b_hospital: "Inside a hospital", b_shelter: "At a shelter", b_colocated: "Shared location",
    b_lookalike: "FQHC Look-Alike", b_hours: (h) => `${h} hrs/week`,
    langSwitch: "Español", langSwitchLang: "es",
  },
  es: {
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
    searching: "Buscando…", locating: "Buscando su ubicación…",
    notFound: "No encontramos ese lugar. Pruebe un código postal de 5 dígitos o una ciudad como “Memphis, TN”.",
    geoFail: "No pudimos obtener su ubicación. Escriba un código postal.",
    none: (r) => `No hay centros de salud a menos de ${r} millas. Pruebe una distancia mayor.`,
    count: (n, place) => `${n} centro${n === 1 ? "" : "s"} de salud cerca de ${place}`,
    yourLocation: "su ubicación", mi: (d) => `a ${d < 10 ? d.toFixed(1) : Math.round(d)} millas`,
    b_school: "En una escuela — puede ser solo para estudiantes", b_mobile: "Unidad móvil", b_seasonal: "De temporada",
    b_hospital: "Dentro de un hospital", b_shelter: "En un refugio", b_colocated: "Ubicación compartida",
    b_lookalike: "FQHC Look-Alike", b_hours: (h) => `${h} h/semana`,
    langSwitch: "English", langSwitchLang: "en",
  },
};
let lang = localStorage.getItem("lang") || (navigator.language || "en").slice(0, 2);
if (!STRINGS[lang]) lang = "en";
const t = (k, ...a) => { const v = STRINGS[lang][k] ?? STRINGS.en[k]; return typeof v === "function" ? v(...a) : v; };

function applyLang() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  const b = $("#lang"); b.textContent = t("langSwitch"); b.lang = t("langSwitchLang");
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
let meta, cities;

async function geocode(q) {
  q = q.trim();
  const zip = q.match(/^\d{5}/)?.[0];
  if (zip) {
    const shard = await getJSON(`zips/${zip.slice(0, 3)}.json`);
    const pt = shard?.[zip];
    return pt ? { lat: pt[0], lon: pt[1], label: zip } : null;
  }
  cities ??= await getJSON("cities.json");
  const norm = (s) => s.toLowerCase().replace(/[^a-z, ]/g, "").replace(/\s+/g, " ").trim();
  const nq = norm(q);
  const keys = Object.keys(cities);
  const hit = keys.find((k) => norm(k) === nq)
    || keys.find((k) => norm(k).replace(",", "") === nq.replace(",", ""))
    || keys.find((k) => norm(k).startsWith(nq));
  return hit ? { lat: cities[hit][0], lon: cities[hit][1], label: hit } : null;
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
const state = { results: null, shown: PAGE, origin: null, view: "list" };

async function run(origin) {
  const radius = +$("#radius").value;
  setStatus(t("searching"));
  const all = await sitesNear(origin.lat, origin.lon, radius);
  state.origin = origin;
  state.all = all;
  state.radius = radius;
  state.shown = PAGE;
  filter();
  render(true);
}

function filter() {
  const hideSchool = $("#hideSchool").checked;
  state.results = state.all.filter((s) => !(hideSchool && s.f?.includes("school")));
}

function setStatus(msg, error = false) {
  const el = $("#status");
  el.textContent = msg || "";
  el.classList.toggle("error", error);
}

function render(focus) {
  const { results, origin } = state;
  const head = $(".results-head");
  const list = $("#list");
  list.replaceChildren();
  if (!results.length) {
    head.hidden = true;
    setStatus(t("none", state.radius));
    $("#more").hidden = true;
    updateMap();
    return;
  }
  setStatus("");
  head.hidden = false;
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

function card(tpl, s) {
  const el = tpl.content.firstElementChild.cloneNode(true);
  el.querySelector(".dist").textContent = t("mi", s.d);
  el.querySelector(".name").textContent = s.n;
  const org = el.querySelector(".org");
  if (s.o && s.o.toLowerCase() !== s.n.toLowerCase()) org.textContent = s.o; else org.remove();
  el.querySelector(".addr").textContent = `${s.a}, ${s.c}, ${s.s} ${s.z}`;

  const badges = el.querySelector(".badges");
  for (const f of s.f || []) {
    if (f === "approx") continue;
    const li = document.createElement("li");
    li.textContent = t(`b_${f}`);
    if (f === "school" || f === "mobile" || f === "seasonal") li.className = "warn";
    badges.append(li);
  }
  if (s.h) { const li = document.createElement("li"); li.textContent = t("b_hours", s.h); badges.append(li); }
  if (!badges.children.length) badges.remove();

  const call = el.querySelector(".call");
  if (s.p) { call.href = `tel:${s.p.replace(/\D/g, "")}`; call.setAttribute("aria-label", `${t("call")} ${s.n}, ${s.p}`); call.querySelector("span").after(` ${s.p}`); }
  else call.remove();
  const dir = el.querySelector(".dir");
  dir.href = `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(`${s.a}, ${s.c}, ${s.s} ${s.z}`)}`;
  dir.setAttribute("aria-label", `${t("directions")} — ${s.n}`);
  const web = el.querySelector(".web");
  if (s.w) { web.href = s.w; web.setAttribute("aria-label", `${t("website")} — ${s.n}`); } else web.remove();
  return el;
}

/* ------------------------------------------------------------------ map (lazy-loaded Leaflet) */
let L, map, layer;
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

async function updateMap() {
  if (state.view !== "map" || !state.results) return;
  await ensureLeaflet();
  if (!map) {
    map = L.map("map", { scrollWheelZoom: false });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);
  }
  layer?.remove();
  layer = L.layerGroup().addTo(map);
  const pts = [];
  for (const s of state.results.slice(0, state.shown)) {
    const m = L.circleMarker([s.y, s.x], { radius: 8, color: "#0d4f4a", fillColor: "#d9622b", fillOpacity: .9, weight: 2 });
    const pop = document.createElement("div");
    pop.innerHTML = "<strong></strong><br><span></span><br><a></a>";
    pop.querySelector("strong").textContent = s.n;
    pop.querySelector("span").textContent = `${s.a}, ${s.c}`;
    const a = pop.querySelector("a");
    if (s.p) { a.href = `tel:${s.p.replace(/\D/g, "")}`; a.textContent = s.p; } else a.remove();
    m.bindPopup(pop).addTo(layer);
    pts.push([s.y, s.x]);
  }
  L.circleMarker([state.origin.lat, state.origin.lon], { radius: 6, color: "#17221f", fillColor: "#fff", fillOpacity: 1, weight: 3 }).addTo(layer);
  pts.push([state.origin.lat, state.origin.lon]);
  map.invalidateSize();
  map.fitBounds(pts, { padding: [30, 30], maxZoom: 14 });
}

function setView(v) {
  state.view = v;
  $("#view-list").setAttribute("aria-pressed", v === "list");
  $("#view-map").setAttribute("aria-pressed", v === "map");
  $("#map").hidden = v !== "map";
  updateMap();
}

/* ------------------------------------------------------------------ URL state (shareable searches) */
function pushURL(q) {
  const u = new URL(location.href);
  u.searchParams.set("q", q);
  u.searchParams.set("r", $("#radius").value);
  history.replaceState(null, "", u);
}

async function searchText(q) {
  setStatus(t("searching"));
  const origin = await geocode(q);
  if (!origin) { $(".results-head").hidden = true; $("#list").replaceChildren(); setStatus(t("notFound"), true); return; }
  pushURL(q);
  await run(origin);
}

/* ------------------------------------------------------------------ wire up */
async function init() {
  applyLang();
  meta = await getJSON("meta.json");
  if (meta) $("#built").textContent = new Date(meta.built).toLocaleDateString(lang, { dateStyle: "medium" });

  $("#search").addEventListener("submit", (e) => { e.preventDefault(); searchText($("#q").value); });
  $("#radius").addEventListener("change", () => { if (state.origin) run(state.origin); });
  $("#hideSchool").addEventListener("change", () => { if (state.all) { filter(); render(false); } });
  $("#more").addEventListener("click", () => { state.shown += PAGE; render(false); });
  $("#view-list").addEventListener("click", () => setView("list"));
  $("#view-map").addEventListener("click", () => setView("map"));
  $("#lang").addEventListener("click", () => {
    lang = lang === "en" ? "es" : "en";
    localStorage.setItem("lang", lang);
    applyLang();
  });
  $("#locate").addEventListener("click", () => {
    if (!navigator.geolocation) return setStatus(t("geoFail"), true);
    setStatus(t("locating"));
    navigator.geolocation.getCurrentPosition(
      (p) => run({ lat: p.coords.latitude, lon: p.coords.longitude, label: "__me__" }),
      () => setStatus(t("geoFail"), true),
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 600000 },
    );
  });

  // City suggestions once the user starts typing letters.
  $("#q").addEventListener("input", async (e) => {
    const v = e.target.value.trim();
    if (v.length < 2 || /^\d/.test(v)) return;
    cities ??= await getJSON("cities.json");
    const lv = v.toLowerCase();
    const opts = Object.keys(cities).filter((k) => k.toLowerCase().startsWith(lv)).slice(0, 8);
    $("#city-list").replaceChildren(...opts.map((o) => Object.assign(document.createElement("option"), { value: o })));
  }, { passive: true });

  const params = new URLSearchParams(location.search);
  if (params.get("r")) $("#radius").value = params.get("r");
  if (params.get("q")) { $("#q").value = params.get("q"); searchText(params.get("q")); }
}

init();
