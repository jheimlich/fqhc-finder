#!/usr/bin/env python3
"""
Static, crawlable pages built from the same HRSA sites build_data.py loads (standard library only).

Output under public/ (English at the root, Spanish under /es/ when it fits the file limit):
  state/index.html                 all states and territories
  state/<st>/index.html            cities and organizations in a state
  city/<st>/<city>/index.html      every site in a city, with the sliding-fee summary when we have one
  center/<oid>/index.html          one page per organization: its sites and fee table
  sitemap.xml                      (a sitemap index plus sitemap-N.xml if there are over 50,000 URLs)

Every value from the data is escaped with html.escape; JSON-LD has <, > and & escaped too.
Check the deploy's file count:  python3 scripts/build_pages.py --check-files public
"""
import hashlib
import html
import json
import os
import re
import shutil
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote

BASE = "https://communityhealthfinder.org"
FILE_LIMIT = 20000  # Cloudflare Pages files per deployment (free plan)
SITEMAP_MAX = 50000  # URLs per sitemap file (sitemaps.org protocol)
GENERATED_DIRS = ("state", "city", "center", "es")

STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "AS": "American Samoa", "GU": "Guam",
    "MP": "Northern Mariana Islands", "PR": "Puerto Rico", "VI": "U.S. Virgin Islands",
    "FM": "Federated States of Micronesia", "MH": "Marshall Islands", "PW": "Palau",
}
STATES_ES = {
    "DC": "Distrito de Columbia", "HI": "Hawái", "LA": "Luisiana", "MI": "Míchigan", "NJ": "Nueva Jersey",
    "NM": "Nuevo México", "NY": "Nueva York", "NC": "Carolina del Norte", "ND": "Dakota del Norte",
    "OR": "Oregón", "PA": "Pensilvania", "SC": "Carolina del Sur", "SD": "Dakota del Sur",
    "WV": "Virginia Occidental", "AS": "Samoa Americana", "MP": "Islas Marianas del Norte",
    "VI": "Islas Vírgenes de EE. UU.", "FM": "Estados Federados de Micronesia", "MH": "Islas Marshall",
}

# Shared copy. emergency/counting must match public/app.js (data-i18n keys of the same name).
T = {
    "en": {
        "brand": "Community Health Finder", "skip": "Skip to main content", "home": "Home", "states": "States",
        "crumbs": "Breadcrumb", "other": "Español", "other_lang": "es",
        "emergency": "In an emergency, call 911. For crisis support, call or text 988.",
        "counting": "We count searches by area (first 3 digits of the ZIP) to see where people need care. "
                    "We never store your income, your exact location, or anything that identifies you.",
        "source": "Data: U.S. Health Resources & Services Administration (HRSA)",
        "updated": "updated",
        "notAffiliated": "Independent public-service project, not affiliated with HRSA.",
        "search": "Search by ZIP code or city",
        "states_title": "Community health centers by state",
        "states_h1": "Community health centers by state",
        "states_desc": "Find a community health center in any U.S. state or territory. {n} locations. "
                       "Care for everyone, with or without insurance. Fees based on income.",
        "state_h1": "Community health centers in {place}",
        "state_title": "Community health centers in {place} ({n})",
        "state_desc": "{n} community health center locations in {place}, in {k}. Care for everyone, "
                      "with or without insurance. Fees based on income.",
        "state_count": "{n} health center locations in {k}.",
        "state_count_1": "1 health center location in {k}.",
        "cities": "Cities", "orgs": "Health center organizations",
        "city_h1": "Community health centers in {place}",
        "city_title": "Low-cost health centers in {place} ({n})",
        "city_desc": "{n} community health centers in {place}. Care for everyone, with or without insurance. "
                     "Fees based on income. Addresses, phones, prices.",
        "city_count": "{n} health center locations in {place}.",
        "city_count_1": "1 health center location in {place}.",
        "near": "Search near {place}",
        "locations": "Locations",
        "center_title": "{org}, {place}",
        "center_desc": "{org}: {n} community health center locations ({place}). Care for everyone, with or "
                       "without insurance. Fees based on income.",
        "center_count": "{n} locations.",
        "center_count_1": "1 location.",
        "part_of": "Part of",
        "what": "What is a community health center?",
        "e1": "Federally Qualified Health Centers (FQHCs) must serve everyone, regardless of insurance or "
              "ability to pay.",
        "e2": "Every center offers a sliding fee discount. If your income is at or below the federal poverty "
              "level, you pay only a small fee or nothing.",
        "tip": "Tip: call ahead. Ask about the “sliding fee scale” and what documents to bring (usually proof "
               "of income and household size).",
        "call": "Call", "directions": "Directions", "website": "Website",
        "b_school": "School-based — may serve students only", "b_mobile": "Mobile unit", "b_seasonal": "Seasonal",
        "b_hospital": "Inside a hospital", "b_shelter": "At a shelter — usually for residents only", "b_colocated": "Shared location",
        "b_lookalike": "FQHC Look-Alike", "b_hours": "{h} hrs/week",
        "b_hoursFew": "Open only {h} hrs/week — call first",
        "fees_h": "Sliding fee ({y} schedule)",
        "fees_range": "Percentages are household income compared with the federal poverty level. "
                      "Above {hi}%, you may pay the full charge.",
        "over_help": "Above {hi}%: you can't be turned away. Ask for the self-pay price before your visit, and about "
                     "payment plans. If you recently lost insurance, you may qualify for lower-cost coverage; the "
                     "center can help you sign up for free.",
        "range": "{a} to {b}", "then": "{a}, then {b}",
        "fees_caption": "Cost by household income, as a percent of the federal poverty level ({y} schedule)",
        "service": "Service", "upto": "Up to {p}%", "above": "Above {p}%", "fullCharge": "full charge",
        "from_sched": "From the center’s {y} sliding fee schedule",
        "na": "ask the center", "source_link": "Source", "stale": "may be out of date",
        "confirm": "Confirm with the center; this is an estimate.",
        "no_schedule": "We don't have this center's fee schedule yet. Ask about the “sliding fee scale.”",
        "sv_label": "Services", "sv_medical": "Medical", "sv_dental": "Dental", "sv_mental_health": "Mental health",
        "sv_substance_use": "Substance use treatment", "sv_vision": "Vision", "sv_pharmacy": "On-site pharmacy",
        "rx_own": "This center reports an on-site pharmacy; ask them about low-cost prescriptions first.",
        "rx_ask": "Need prescriptions?", "rx_link": "Compare cash prices at Mark Cuban Cost Plus Drugs",
        "rx_na": "(not affiliated)",
        "rep_h": "Help keep this page right",
        "rep_wrong": "See a wrong price or detail? Tell us", "rep_what": "What's wrong?",
        "rep_k_price": "A price", "rep_k_info": "Phone, address or hours", "rep_k_closed": "This location closed",
        "rep_k_other": "Something else", "rep_note": "What did you find?",
        "rep_sched": "Is this your center? Send us your sliding-fee schedule",
        "rep_url": "Link to your fee schedule (web page or PDF)", "rep_snote": "Anything we should know (optional)",
        "rep_email": "Your work email, if you'd like a reply (optional)",
        "rep_send": "Send", "rep_fine": "Don't include health information. A person reads every report before "
        "anything on this page changes. An email is deleted once we've answered.",
        "sv_note": "Offered somewhere in this organization; call to ask which locations.",
        "sv_source": "From the center's {year} report to HRSA.",
        "sv_unknown": "Services: not reported — call to ask.",
        "svc_medical": "Doctor visit", "svc_dental": "Dental", "svc_behavioral": "Mental health",
        "svc_vision": "Eye care", "svc_pharmacy": "Pharmacy", "svc_lab": "Lab", "svc_other": "Other",
        "pctOff": "{a}% off", "costPlus": "cost + ${a}",
    },
    "es": {
        "brand": "Buscador de Salud Comunitaria", "skip": "Ir al contenido principal", "home": "Inicio",
        "states": "Estados", "crumbs": "Ubicación en el sitio", "other": "English", "other_lang": "en",
        "emergency": "En una emergencia, llame al 911. Para apoyo en crisis, llame o envíe un texto al 988.",
        "counting": "Contamos las búsquedas por zona (los 3 primeros dígitos del código postal) para saber dónde "
                    "se necesita atención. Nunca guardamos sus ingresos, su ubicación exacta ni nada que lo "
                    "identifique.",
        "source": "Datos: Administración de Recursos y Servicios de Salud de EE. UU. (HRSA)",
        "updated": "actualizados el",
        "notAffiliated": "Proyecto independiente de servicio público, sin afiliación con HRSA.",
        "search": "Buscar por código postal o ciudad",
        "states_title": "Centros de salud comunitarios por estado",
        "states_h1": "Centros de salud comunitarios por estado",
        "states_desc": "Encuentre un centro de salud comunitario en cualquier estado o territorio de EE. UU. "
                       "{n} sitios. Atención para todos, con o sin seguro. El costo depende de sus ingresos.",
        "state_h1": "Centros de salud comunitarios en {place}",
        "state_title": "Centros de salud comunitarios en {place} ({n})",
        "state_desc": "{n} sitios de centros de salud comunitarios en {place}, en {k}. Atención para "
                      "todos, con o sin seguro. El costo depende de sus ingresos.",
        "state_count": "{n} sitios de centros de salud en {k}.",
        "state_count_1": "1 sitio de centro de salud en {k}.",
        "cities": "Ciudades", "orgs": "Organizaciones de centros de salud",
        "city_h1": "Centros de salud comunitarios en {place}",
        "city_title": "Centros de salud de bajo costo en {place} ({n})",
        "city_desc": "{n} centros de salud comunitarios en {place}. Atención para todos, con o sin seguro. "
                     "El costo depende de sus ingresos. Direcciones, teléfonos, precios.",
        "city_count": "{n} sitios de centros de salud en {place}.",
        "city_count_1": "1 sitio de centro de salud en {place}.",
        "near": "Buscar cerca de {place}",
        "locations": "Sitios",
        "center_title": "{org}, {place}",
        "center_desc": "{org}: {n} sitios de centros de salud comunitarios ({place}). Atención para todos, con o "
                       "sin seguro. El costo depende de sus ingresos.",
        "center_count": "{n} sitios.",
        "center_count_1": "1 sitio.",
        "part_of": "Parte de",
        "what": "¿Qué es un centro de salud comunitario?",
        "e1": "Los Centros de Salud Calificados Federalmente (FQHC) deben atender a todos, sin importar su "
              "seguro o capacidad de pago.",
        "e2": "Todos los centros ofrecen descuentos según una escala móvil. Si sus ingresos están en o por "
              "debajo del nivel federal de pobreza, paga poco o nada.",
        "tip": "Consejo: llame antes. Pregunte por la “escala de tarifas móvil” y qué documentos llevar "
               "(normalmente comprobante de ingresos y tamaño del hogar).",
        "call": "Llamar", "directions": "Cómo llegar", "website": "Sitio web",
        "b_school": "En una escuela — puede ser solo para estudiantes", "b_mobile": "Unidad móvil",
        "b_seasonal": "De temporada", "b_hospital": "Dentro de un hospital", "b_shelter": "En un refugio — normalmente solo para residentes",
        "b_colocated": "Ubicación compartida", "b_lookalike": "FQHC Look-Alike", "b_hours": "{h} h/semana",
        "b_hoursFew": "Abierto solo {h} h/semana — llame antes",
        "fees_h": "Escala de tarifas móvil ({y})",
        "fees_range": "Los porcentajes son los ingresos del hogar comparados con el nivel federal de pobreza. "
                      "Por encima del {hi}%, puede que pague la tarifa completa.",
        "over_help": "Más del {hi}%: no lo pueden rechazar. Pregunte el precio sin seguro antes de su cita y por "
                     "planes de pago. Si perdió su seguro hace poco, puede que califique para una cobertura de menor "
                     "costo; el centro le puede ayudar a inscribirse gratis.",
        "range": "{a} a {b}", "then": "{a}, luego {b}",
        "fees_caption": "Costo según los ingresos del hogar, como porcentaje del nivel federal de pobreza "
                        "(escala {y})",
        "service": "Servicio", "upto": "Hasta {p}%", "above": "Más de {p}%", "fullCharge": "tarifa completa",
        "from_sched": "Según la escala de tarifas {y} del centro",
        "na": "pregunte al centro", "source_link": "Fuente", "stale": "puede estar desactualizada",
        "confirm": "Confirme con el centro; esto es un estimado.",
        "no_schedule": "Aún no tenemos la escala de tarifas de este centro. Pregunte por la “escala de tarifas móvil.”",
        "sv_label": "Servicios", "sv_medical": "Atención médica", "sv_dental": "Dental", "sv_mental_health": "Salud mental",
        "sv_substance_use": "Tratamiento por uso de sustancias", "sv_vision": "Visión", "sv_pharmacy": "Farmacia en el centro",
        "rx_own": "Este centro informa que tiene farmacia propia; pregunte primero por medicamentos de bajo costo.",
        "rx_ask": "¿Necesita medicamentos?", "rx_link": "Compare precios en efectivo en Mark Cuban Cost Plus Drugs",
        "rx_na": "(sin afiliación; sitio en inglés)",
        "rep_h": "Ayúdenos a mantener esta página correcta",
        "rep_wrong": "¿Ve un precio o dato equivocado? Avísenos", "rep_what": "¿Qué está mal?",
        "rep_k_price": "Un precio", "rep_k_info": "Teléfono, dirección u horario", "rep_k_closed": "Este lugar cerró",
        "rep_k_other": "Otra cosa", "rep_note": "¿Qué encontró?",
        "rep_sched": "¿Trabaja en este centro? Envíenos su escala de tarifas móvil",
        "rep_url": "Enlace a su escala de tarifas (página web o PDF)", "rep_snote": "Algo que debamos saber (opcional)",
        "rep_email": "Su correo de trabajo, si desea respuesta (opcional)",
        "rep_send": "Enviar", "rep_fine": "No incluya información de salud. Una persona lee cada reporte antes de "
        "cambiar algo en esta página. El correo se borra cuando le respondemos.",
        "sv_note": "Se ofrecen en alguna clínica de esta organización; llame para preguntar en cuáles.",
        "sv_source": "Según el informe de {year} del centro a HRSA.",
        "sv_unknown": "Servicios: no informados — llame para preguntar.",
        "svc_medical": "Consulta médica", "svc_dental": "Dental", "svc_behavioral": "Salud mental",
        "svc_vision": "Cuidado de la vista", "svc_pharmacy": "Farmacia", "svc_lab": "Laboratorio",
        "svc_other": "Otro",
        "pctOff": "{a}% de descuento", "costPlus": "costo + ${a}",
    },
}

ICON = ("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' "
        "height='32' rx='8' fill='%230d4f4a'/><path d='M13 7h6v6h6v6h-6v6h-6v-6H7v-6h6z' fill='%23f4efe6'/></svg>")

esc = html.escape


def slugify(s: str) -> str:
    """Safe ASCII slug: accents folded, anything else becomes '-'. Never empty."""
    folded = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return slug or "x" + hashlib.sha1((s or "").encode("utf-8")).hexdigest()[:8]


def is_web(u: str) -> bool:
    return (u or "").lower().startswith(("http://", "https://"))


EXT = re.compile(r"\s*(?:x|ext\.?|extension)\s*(\d+)\s*$", re.I)


def parse_phone(p: str):
    """(10 digits, extension) or ("", "") when the number isn't dialable. HRSA writes '215-985-4448 x54448'."""
    p = p or ""
    m = EXT.search(p)
    ext = m.group(1) if m else ""
    d = re.sub(r"\D", "", p[:m.start()] if m else p)
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return (d, ext) if len(d) == 10 else ("", "")


def phone_text(p: str) -> str:
    """Display form; the HRSA text as-is when we can't parse it."""
    d, ext = parse_phone(p)
    if not d:
        return (p or "").strip()
    return f"({d[:3]}) {d[3:6]}-{d[6:]}" + (f", ext. {ext}" if ext else "")


def state_name(st: str, lang: str) -> str:
    if lang == "es" and st in STATES_ES:
        return STATES_ES[st]
    return STATES.get(st, st)


def tr(lang: str, key: str, **kw) -> str:
    if kw.get("n") == 1 and key + "_1" in T[lang]:
        key += "_1"  # singular
    s = T[lang][key]
    return s.format(**kw) if kw else s


def cities_n(lang: str, k: int) -> str:
    one, many = ("ciudad", "ciudades") if lang == "es" else ("city", "cities")
    return f"{k} {one if k == 1 else many}"


def href(lang: str, path: str) -> str:
    """Site-relative URL of a page path like 'city/tn/x/' in a language."""
    return ("/es/" if lang == "es" else "/") + path


def search_href(lang: str, q: str = "") -> str:
    """Link into the search, always naming the page's language (a stored Spanish choice must not leak into
    an English page's search, nor the reverse)."""
    params = []
    if q:
        params.append("q=" + quote(q, safe=""))
    params.append("lang=" + ("es" if lang == "es" else "en"))
    return "/?" + "&".join(params)


def ld_json(obj) -> str:
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return s.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


# ---------------------------------------------------------------- grouping

class Plan:
    """Sites grouped into states, cities and organizations; the page tree."""

    def __init__(self, sites, cities_index):
        self.states = defaultdict(list)           # st -> sites
        self.cities = defaultdict(list)           # (st, slug) -> sites
        self.orgs = defaultdict(list)             # oid -> sites
        for s in sites:
            st = s["s"]
            if not st:
                continue
            self.states[st].append(s)
            if s["c"].strip():
                self.cities[(st, slugify(s["c"]))].append(s)
            self.orgs[s["oid"]].append(s)
        self.city_name = {k: Counter(x["c"].strip().title() for x in v).most_common(1)[0][0]
                          for k, v in self.cities.items()}
        self.city_q = {}
        for k, v in self.cities.items():
            keys = [f"{x['c'].strip().title()}, {k[0]}" for x in v]
            hit = next((q for q in keys if q in cities_index), None)
            self.city_q[k] = hit or next((x["z"] for x in v if x["z"]), "")
        self.org_title_dupes = set()
        self.services = {"year": None, "orgs": {}}
        self.org_name = {oid: Counter(x["o"] for x in v).most_common(1)[0][0] for oid, v in self.orgs.items()}

    def pages_per_lang(self) -> int:
        return 1 + len(self.states) + len(self.cities) + len(self.orgs)


def state_path(st):
    return f"state/{slugify(st)}/"


def city_path(key):
    return f"city/{slugify(key[0])}/{key[1]}/"


def center_path(oid):
    return f"center/{slugify(oid)}/"


# ---------------------------------------------------------------- page chrome

def layout(lang, langs, path, title, desc, crumbs, body, graph, built=None):
    """crumbs: [(label, path or None)], the last is the current page."""
    t = T[lang]
    url = BASE + href(lang, path)
    alternates = ""
    switch = ""
    if "es" in langs:
        alternates = "".join(
            f'\n  <link rel="alternate" hreflang="{code}" href="{BASE}{href(l, path)}">'
            for code, l in (("en", "en"), ("es", "es"), ("x-default", "en")))
        other = t["other_lang"]
        switch = (f'<a class="lang" href="{href(other, path)}" lang="{other}" hreflang="{other}">'
                  f'{esc(t["other"])}</a>')
    items, ld_items = [], []
    for i, (label, p) in enumerate(crumbs, start=1):
        ld_items.append({"@type": "ListItem", "position": i, "name": label,
                         "item": BASE + (href(lang, p) if p is not None else href(lang, ""))})
        if i == len(crumbs):
            items.append(f'<li aria-current="page">{esc(label)}</li>')
        else:
            items.append(f'<li><a href="{href(lang, p) if p is not None else search_href(lang)}">{esc(label)}</a></li>')
    ld_items[0]["item"] = BASE + "/"
    graph = list(graph) + [{"@type": "BreadcrumbList", "itemListElement": ld_items}]
    ld = ld_json({"@context": "https://schema.org", "@graph": graph})
    updated = f', {esc(t["updated"])} <time datetime="{esc(built)}">{esc(built)}</time>' if built else ""
    locale = "es_US" if lang == "es" else "en_US"
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)} · {esc(t["brand"])}</title>
  <meta name="description" content="{esc(desc)}">
  <link rel="canonical" href="{url}">{alternates}
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="{esc(t["brand"])}">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(desc)}">
  <meta property="og:url" content="{url}">
  <meta property="og:locale" content="{locale}">
  <meta name="theme-color" content="#0d4f4a">
  <link rel="icon" href="{ICON}">
  <link rel="stylesheet" href="/styles.css">
  <script type="application/ld+json">{ld}</script>
</head>
<body class="page">
  <a class="skip" href="#main">{esc(t["skip"])}</a>
  <header class="top">
    <a class="brand" href="{search_href(lang)}">
      <span class="brand-mark" aria-hidden="true"></span>
      <span>{esc(t["brand"])}</span>
    </a>
    {switch}
  </header>
  <nav aria-label="{esc(t["crumbs"])}" class="crumbs"><ol>{"".join(items)}</ol></nav>
  <main id="main">
{body}
  </main>
  <footer class="foot">
    <p>{esc(t["source"])}{updated}. {esc(t["notAffiliated"])}</p>
    <p data-i18n="emergency">{esc(t["emergency"])}</p>
    <p data-i18n="counting">{esc(t["counting"])}</p>
  </footer>
</body>
</html>
"""


def explainer(lang):
    t = T[lang]
    return f"""    <section class="explain" aria-labelledby="what">
      <h2 id="what">{esc(t["what"])}</h2>
      <p>{esc(t["e1"])}</p>
      <p>{esc(t["e2"])}</p>
      <p class="tip">{esc(t["tip"])}</p>
    </section>"""


# ---------------------------------------------------------------- prices

def fmt_fee(lang, ftype, a):
    if a is None:
        return tr(lang, "na")
    if ftype == "percent_discount":
        return tr(lang, "fullCharge") if a == 0 else tr(lang, "pctOff", a=a)
    amt = str(a) if float(a).is_integer() else f"{a:.2f}"
    if ftype == "cost_plus":
        return tr(lang, "costPlus", a=amt)
    return f"${int(a) if float(a).is_integer() else amt}"


def level_type(f, i):
    """A row may change type across income levels (e.g. a $30 nominal fee, then % off); `types` says which."""
    return f["types"][i] if f.get("types") else f["type"]


def primary_fees(sched):
    seen, out = set(), []
    for f in sched["fees"]:
        if f.get("primary") and f["service"] not in seen:
            seen.add(f["service"])
            out.append(f)
    return out


# A site whose name says dental and not medical ("Northside Dental Clinic"). Same rule as dentalOnly in public/app.js.
_DENTAL = re.compile(r"\bdent(al|ist|istry)\b", re.I)
_MEDICAL = re.compile(r"\bmedical\b", re.I)


def dental_only(name: str) -> bool:
    return bool(_DENTAL.search(name or "")) and not _MEDICAL.search(name or "")


def dental_first(fees, dental_site):
    """For a dental-only site: the dental row first, or a placeholder (amounts None = ask the center) when the
    schedule has none, so dental is never silently missing. Other sites keep the schedule's order."""
    if not dental_site:
        return fees
    dental = [f for f in fees if f["service"] == "dental"]
    return (dental or [{"service": "dental", "amounts": None}]) + [f for f in fees if f["service"] != "dental"]


def source_note(lang, sched):
    stale = f' ({esc(tr(lang, "stale"))})' if sched.get("stale") else ""
    link = (f' · <a href="{esc(sched["source"])}" rel="noopener">{esc(tr(lang, "source_link"))}</a>'
            if is_web(sched.get("source", "")) else "")
    return f'{esc(tr(lang, "from_sched", y=sched["fpg_year"]))}{stale}{link}. {esc(tr(lang, "confirm"))}'


def price_summary(lang, sched, site_name=""):
    lis = []
    tiers = sched["tiers"]
    for f in dental_first(primary_fees(sched), dental_only(site_name)):
        if f["amounts"] is None:
            lis.append(f'<li>{esc(tr(lang, "svc_dental"))}: {esc(tr(lang, "na"))}</li>')
            continue
        # Name the income tier of each end, so a missing (null) tier is never implied to be the cheapest.
        # A row that changes type gets one range per run of the same type ("$30 …, then 75% off … to 25% off …"),
        # so dollars and percents are never joined into one range.
        runs = []
        for i, a in enumerate(f["amounts"]):
            if a is None:
                continue
            ft = level_type(f, i)
            val = f"{fmt_fee(lang, ft, a)} ({tr(lang, 'upto', p=tiers[i]).lower()})"
            if runs and runs[-1][0] == ft:
                runs[-1][1].append(val)
            else:
                runs.append((ft, [val]))
        if not runs:
            continue
        parts = [v[0] if len(v) == 1 else tr(lang, "range", a=v[0], b=v[-1]) for _, v in runs]
        rng = parts[0]
        for p in parts[1:]:
            rng = tr(lang, "then", a=rng, b=p)
        unit = f' {esc(f["unit"])}' if f.get("unit") else ""
        lis.append(f'<li>{esc(tr(lang, "svc_" + f["service"]))}: {esc(rng)}{unit}</li>')
    if not lis:
        return ""
    return (f'<div class="price known"><strong>{esc(tr(lang, "fees_h", y=sched["fpg_year"]))}</strong>'
            f'<ul>{"".join(lis)}</ul><p class="fine">{esc(tr(lang, "fees_range", hi=tiers[-1]))}'
            f' {source_note(lang, sched)}</p><p class="over">{esc(tr(lang, "over_help", hi=tiers[-1]))}</p></div>')


def fee_table(lang, sched, dental_site=False):
    fees = primary_fees(sched)
    if not fees:
        return ""
    tiers = sched["tiers"]
    head = "".join(f'<th scope="col">{esc(tr(lang, "upto", p=p))}</th>' for p in tiers)
    head += f'<th scope="col">{esc(tr(lang, "above", p=tiers[-1]))}</th>'

    def row(f):
        label = f'<tr><th scope="row">{esc(tr(lang, "svc_" + f["service"]))}</th>'
        if f["amounts"] is None:
            return label + f'<td colspan="{len(tiers) + 1}">{esc(tr(lang, "na"))}</td></tr>'
        return (label + "".join(f'<td>{esc(fmt_fee(lang, level_type(f, i), a))}</td>' for i, a in enumerate(f["amounts"]))
                + f'<td>{esc(tr(lang, "fullCharge"))}</td></tr>')
    rows = "".join(row(f) for f in dental_first(fees, dental_site))
    return f"""    <section aria-labelledby="fees">
      <h2 id="fees" class="section-title">{esc(tr(lang, "fees_h", y=sched["fpg_year"]))}</h2>
      <p class="table-caption fine" id="fees-cap">{esc(tr(lang, "fees_caption", y=sched["fpg_year"]))}</p>
      <div class="table-wrap"><table class="fees" aria-describedby="fees-cap">
        <thead><tr><th scope="col">{esc(tr(lang, "service"))}</th>{head}</tr></thead>
        <tbody>{rows}</tbody>
      </table></div>
      <p class="over">{esc(tr(lang, "over_help", hi=tiers[-1]))}</p>
      <p class="fine">{source_note(lang, sched)}</p>
    </section>"""


# ---------------------------------------------------------------- site cards and JSON-LD

def clinic_ld(s, org_name):
    node = {
        "@type": "MedicalClinic", "name": s["n"],
        "address": {"@type": "PostalAddress", "streetAddress": s["a"], "addressLocality": s["c"].strip().title(),
                    "addressRegion": s["s"], "postalCode": s["z"], "addressCountry": "US"},
        "geo": {"@type": "GeoCoordinates", "latitude": s["y"], "longitude": s["x"]},
        "parentOrganization": {"@type": "MedicalOrganization", "name": org_name,
                               "url": BASE + "/" + center_path(s["oid"])},
    }
    d, ext = parse_phone(s["p"])
    if d:
        node["telephone"] = f"+1-{d[:3]}-{d[3:6]}-{d[6:]}" + (f" ext. {ext}" if ext else "")
    if is_web(s["w"]):
        node["url"] = s["w"]
    return node


SERVICE_ORDER = ("medical", "dental", "mental_health", "substance_use", "vision", "pharmacy")


def services_line(lang, services, oid):
    """The organization's services from UDS; unknown, withheld and empty all read 'not reported'."""
    t = T[lang]
    have = (services or {}).get("orgs", {}).get(oid)
    if not have:
        return f'<p class="services">{esc(t["sv_unknown"])}</p>'
    names = " · ".join(t["sv_" + k] for k in SERVICE_ORDER if k in have)
    src = tr(lang, "sv_source", year=services.get("year")) if services.get("year") else ""
    return (f'<p class="services"><strong>{esc(t["sv_label"])}: {esc(names)}</strong> '
            f'<span class="fine">{esc(t["sv_note"])} {esc(src)}</span></p>')


COST_PLUS = "https://costplusdrugs.com/"


def rx_note(lang, services, oid):
    """Center pages only: prescriptions. An org that reports an on-site pharmacy is named first; no tracking codes."""
    t = T[lang]
    own = "pharmacy" in ((services or {}).get("orgs", {}).get(oid) or [])
    first = f'{esc(t["rx_own"])} ' if own else ""
    return (f'    <p class="fine rx">{first}{esc(t["rx_ask"])} <a href="{COST_PLUS}" target="_blank" rel="noopener">'
            f'{esc(t["rx_link"])}</a> {esc(t["rx_na"])}</p>')


def report_forms(lang, oid, priced):
    """Two plain forms posting to functions/api/report.js; no JavaScript. A center with no prices gets the
    'send us your schedule' form first and open. `website` is a honeypot: hidden from people, filled by bots."""
    t = T[lang]
    common = (f'<input type="hidden" name="oid" value="{esc(oid)}"><input type="hidden" name="lang" value="{lang}">'
              '<p class="hp" aria-hidden="true"><label>Website <input name="website" tabindex="-1" autocomplete="off">'
              '</label></p>')
    opts = "".join(f'<option value="{k}">{esc(t["rep_k_" + k])}</option>' for k in ("price", "info", "closed", "other"))
    send = f'<p><button class="btn primary" type="submit">{esc(t["rep_send"])}</button></p>'
    wrong = (f'<details class="report"><summary>{esc(t["rep_wrong"])}</summary>'
             f'<form action="/api/report" method="post">{common}'
             f'<p><label>{esc(t["rep_what"])} <select name="kind">{opts}</select></label></p>'
             f'<p><label>{esc(t["rep_note"])} <textarea name="note" maxlength="1000" rows="3" required></textarea>'
             f'</label></p>{send}</form></details>')
    sched = (f'<details class="report"{"" if priced else " open"}><summary>{esc(t["rep_sched"])}</summary>'
             f'<form action="/api/report" method="post">{common}<input type="hidden" name="kind" value="schedule">'
             f'<p><label>{esc(t["rep_url"])} <input type="url" name="url" maxlength="500" required></label></p>'
             f'<p><label>{esc(t["rep_snote"])} <textarea name="note" maxlength="1000" rows="2"></textarea></label></p>'
             f'<p><label>{esc(t["rep_email"])} <input type="email" name="email" maxlength="200" autocomplete="email">'
             f'</label></p>{send}</form></details>')
    first, second = (wrong, sched) if priced else (sched, wrong)
    return (f'    <section id="report" class="reports" aria-labelledby="report-h">\n'
            f'      <h2 id="report-h" class="section-title">{esc(t["rep_h"])}</h2>\n'
            f'      {first}\n      {second}\n      <p class="fine">{esc(t["rep_fine"])}</p>\n    </section>')


def addr_text(s) -> str:
    """'1 Main St, Kolonia, FM 96941', with blank parts left out (never ', , FM')."""
    return ", ".join(p for p in (s["a"].strip(), s["c"].strip().title(), f'{s["s"]} {s["z"]}'.strip()) if p)


# Same rule as app.js: shelter clinics usually serve residents only; under 20 hrs/week is easy to miss.
WARN_FLAGS = {"school", "mobile", "seasonal", "shelter"}
LIMITED_HOURS = 20


def card(lang, s, plan, pricing, show_org=True, show_city_link=False):
    t = T[lang]
    addr = addr_text(s)
    org = ""
    if show_org and s["o"] and s["o"].lower() != s["n"].lower():
        org = (f'<p class="org">{esc(t["part_of"])} '
               f'<a href="{href(lang, center_path(s["oid"]))}">{esc(plan.org_name[s["oid"]])}</a></p>')
    elif show_org:
        org = f'<p class="org"><a href="{href(lang, center_path(s["oid"]))}">{esc(plan.org_name[s["oid"]])}</a></p>'
    place = ""
    if show_city_link and s["c"].strip():
        key = (s["s"], slugify(s["c"]))
        place = f'<p class="dist"><a href="{href(lang, city_path(key))}">{esc(plan.city_name[key])}, {esc(s["s"])}</a></p>'
    badges = [(esc(t["b_" + f]), f in WARN_FLAGS) for f in s.get("f", []) if "b_" + f in t]
    if s.get("h"):
        few = s["h"] < LIMITED_HOURS
        badges.append((esc(tr(lang, "b_hoursFew" if few else "b_hours", h=s["h"])), few))
    badge_html = ('<ul class="badges">' + "".join(f'<li class="warn">{b}</li>' if w else f"<li>{b}</li>"
                                                  for b, w in badges) + "</ul>") if badges else ""
    sched = pricing.get(s["oid"])
    price = price_summary(lang, sched, s["n"]) if sched else ""
    actions = []
    d, ext = parse_phone(s["p"])
    shown = phone_text(s["p"])
    if d:
        dial = f"+1{d}" + (f",{ext}" if ext else "")  # the comma pauses, then dials the extension
        actions.append(f'<a class="btn primary" href="tel:{dial}" aria-label="{esc(t["call"])} {esc(s["n"])}, '
                       f'{esc(shown)}">{esc(t["call"])} {esc(shown)}</a>')
    elif shown:
        actions.append(f'<p class="phone">{esc(shown)}</p>')
    actions.append(f'<a class="btn secondary" href="https://www.google.com/maps/dir/?api=1&amp;destination='
                   f'{quote(addr, safe="")}" rel="noopener" aria-label="{esc(t["directions"])} — {esc(s["n"])}">'
                   f'{esc(t["directions"])}</a>')
    if is_web(s["w"]):
        actions.append(f'<a class="btn secondary" href="{esc(s["w"])}" rel="noopener" '
                       f'aria-label="{esc(t["website"])} — {esc(s["n"])}">{esc(t["website"])}</a>')
    return f"""      <li class="card">
        <div class="card-main">
          {place}<h3 class="name">{esc(s["n"])}</h3>
          {org}
          <address class="addr">{esc(addr)}</address>
          {services_line(lang, plan.services, s["oid"]) if show_org else ""}{badge_html}
        </div>
        <div class="actions">{"".join(actions)}</div>{price}
      </li>"""


# ---------------------------------------------------------------- pages

def states_index_page(lang, langs, plan, built):
    t = T[lang]
    total = sum(len(v) for v in plan.states.values())
    order = sorted(plan.states, key=lambda st: state_name(st, lang))
    lis = "".join(f'<li><a href="{href(lang, state_path(st))}">{esc(state_name(st, lang))}</a> '
                  f'<span class="count">({len(plan.states[st])})</span></li>' for st in order)
    body = f"""    <section class="page-head">
      <h1>{esc(t["states_h1"])}</h1>
      <p><a class="btn primary" href="{search_href(lang)}">{esc(t["search"])}</a></p>
    </section>
    <ul class="city-list">{lis}</ul>
{explainer(lang)}"""
    return layout(lang, langs, "state/", t["states_title"], tr(lang, "states_desc", n=total),
                  [(t["home"], None), (t["states"], "state/")], body, [], built)


def state_page(lang, langs, plan, st, built):
    t = T[lang]
    sites = plan.states[st]
    name = state_name(st, lang)
    keys = sorted((k for k in plan.cities if k[0] == st), key=lambda k: (plan.city_name[k], k[1]))
    oids = sorted({s["oid"] for s in sites}, key=lambda o: (plan.org_name[o].lower(), o))
    city_lis = "".join(f'<li><a href="{href(lang, city_path(k))}">{esc(plan.city_name[k])}</a> '
                       f'<span class="count">({len(plan.cities[k])})</span></li>' for k in keys)
    shared = {n for n, c in Counter(plan.org_name[o].lower() for o in oids).items() if c > 1}

    def org_label(o):
        name = plan.org_name[o]
        if name.lower() not in shared:
            return name
        cities = Counter(s["c"].strip().title() for s in plan.orgs[o] if s["s"] == st and s["c"].strip())
        return f"{name} ({sorted(cities.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]})" if cities else name
    org_lis = "".join(f'<li><a href="{href(lang, center_path(o))}">{esc(org_label(o))}</a></li>' for o in oids)
    body = f"""    <section class="page-head">
      <h1>{esc(tr(lang, "state_h1", place=name))}</h1>
      <p class="lede">{esc(tr(lang, "state_count", n=len(sites), k=cities_n(lang, len(keys))))}</p>
      <p><a class="btn primary" href="{search_href(lang)}">{esc(t["search"])}</a></p>
    </section>
    <section aria-labelledby="cities">
      <h2 id="cities" class="section-title">{esc(t["cities"])}</h2>
      <ul class="city-list">{city_lis}</ul>
    </section>
    <section aria-labelledby="orgs">
      <h2 id="orgs" class="section-title">{esc(t["orgs"])}</h2>
      <ul class="city-list">{org_lis}</ul>
    </section>
{explainer(lang)}"""
    graph = [{"@type": "AdministrativeArea", "name": name}]
    return layout(lang, langs, state_path(st), tr(lang, "state_title", place=name, n=len(sites)),
                  tr(lang, "state_desc", place=name, n=len(sites), k=cities_n(lang, len(keys))),
                  [(t["home"], None), (t["states"], "state/"), (name, state_path(st))], body, graph, built)


def city_page(lang, langs, plan, key, pricing, built):
    t = T[lang]
    st = key[0]
    sites = sorted(plan.cities[key], key=lambda s: (s["n"].lower(), s["a"]))
    place = f"{plan.city_name[key]}, {st}"
    long_place = f"{plan.city_name[key]}, {state_name(st, lang)}"
    cards = "\n".join(card(lang, s, plan, pricing) for s in sites)
    body = f"""    <section class="page-head">
      <h1>{esc(tr(lang, "city_h1", place=place))}</h1>
      <p class="lede">{esc(tr(lang, "city_count", n=len(sites), place=long_place))}</p>
      <p><a class="btn primary" href="{esc(search_href(lang, plan.city_q[key]))}">{esc(tr(lang, "near", place=place))}</a></p>
    </section>
    <section aria-labelledby="locs">
      <h2 id="locs" class="section-title">{esc(t["locations"])}</h2>
      <ol class="cards">
{cards}
      </ol>
    </section>
{explainer(lang)}"""
    graph = [clinic_ld(s, plan.org_name[s["oid"]]) for s in sites]
    return layout(lang, langs, city_path(key), tr(lang, "city_title", place=place, n=len(sites)),
                  tr(lang, "city_desc", place=long_place, n=len(sites)),
                  [(t["home"], None), (state_name(st, lang), state_path(st)), (plan.city_name[key], city_path(key))],
                  body, graph, built)


def center_page(lang, langs, plan, oid, pricing, built):
    t = T[lang]
    sites = sorted(plan.orgs[oid], key=lambda s: (s["s"], s["c"].strip().title(), s["n"].lower()))
    name = plan.org_name[oid]
    main_st = Counter(s["s"] for s in sites).most_common(1)[0][0]
    city_keys = {(s["s"], slugify(s["c"])) for s in sites if s["c"].strip()}
    if len(city_keys) == 1:
        k = next(iter(city_keys))
        place = f"{plan.city_name[k]}, {k[0]}"
    else:
        place = ", ".join(sorted({s["s"] for s in sites}))
    # Disambiguate organizations that share a name with the HRSA id.
    title = tr(lang, "center_title", org=name, place=place)
    if plan.org_title_dupes and (name, place) in plan.org_title_dupes:
        title += f" ({oid})"
    sched = pricing.get(oid)
    cards = "\n".join(card(lang, s, plan, {}, show_org=False, show_city_link=True) for s in sites)
    # Pre-fill the search with the org's most common city (ties: by city name), like city pages do.
    per_city = Counter((s["s"], slugify(s["c"])) for s in sites if s["c"].strip())
    top = min(per_city, key=lambda c: (-per_city[c], plan.city_name[c], c)) if per_city else None
    q = plan.city_q[top] if top else ""
    no_schedule = f'    <p class="price">{esc(t["no_schedule"])}</p>'  # same note as the search cards
    body = f"""    <section class="page-head">
      <h1>{esc(name)}</h1>
      <p class="lede">{esc(tr(lang, "center_count", n=len(sites)))}</p>
      {services_line(lang, plan.services, oid)}
      <p><a class="btn primary" href="{esc(search_href(lang, q))}">{esc(t["search"])}</a></p>
    </section>
{fee_table(lang, sched, any(dental_only(s["n"]) for s in sites)) if sched else no_schedule}
{rx_note(lang, plan.services, oid)}
    <section aria-labelledby="locs">
      <h2 id="locs" class="section-title">{esc(t["locations"])}</h2>
      <ol class="cards">
{cards}
      </ol>
    </section>
{report_forms(lang, oid, bool(sched))}
{explainer(lang)}"""
    org = {"@type": "MedicalOrganization", "name": name, "url": BASE + "/" + center_path(oid)}
    graph = [org] + [clinic_ld(s, name) for s in sites]
    return layout(lang, langs, center_path(oid), title, tr(lang, "center_desc", org=name, n=len(sites), place=place),
                  [(t["home"], None), (state_name(main_st, lang), state_path(main_st)), (name, center_path(oid))],
                  body, graph, built)


def _org_title_dupes(plan):
    seen = Counter()
    for oid, sites in plan.orgs.items():
        cities = {(s["s"], slugify(s["c"])) for s in sites if s["c"].strip()}
        place = (f"{plan.city_name[next(iter(cities))]}, {next(iter(cities))[0]}" if len(cities) == 1
                 else ", ".join(sorted({s["s"] for s in sites})))
        seen[(plan.org_name[oid], place)] += 1
    return {k for k, n in seen.items() if n > 1}


def render_pages(sites, pricing, cities_index, langs=("en", "es"), built=None, plan=None, max_fail=0.01,
                 services=None):
    """Yield (relative path, html) for every generated page.

    A page that fails to render (one bad record) is logged and skipped, so it never reaches the sitemap.
    More than max_fail of all pages failing means something systemic: stop the build."""
    plan = plan or Plan(sites, cities_index)
    plan.org_title_dupes = _org_title_dupes(plan)
    if services is not None:
        plan.services = services
    jobs = []
    for lang in langs:
        pre = "es/" if lang == "es" else ""
        jobs.append((pre + "state/index.html", states_index_page, (lang, langs, plan, built)))
        jobs += [(pre + state_path(st) + "index.html", state_page, (lang, langs, plan, st, built))
                 for st in sorted(plan.states)]
        jobs += [(pre + city_path(k) + "index.html", city_page, (lang, langs, plan, k, pricing, built))
                 for k in sorted(plan.cities)]
        jobs += [(pre + center_path(o) + "index.html", center_page, (lang, langs, plan, o, pricing, built))
                 for o in sorted(plan.orgs)]
    failed = 0
    for path, fn, args in jobs:
        try:
            page = fn(*args)
        except Exception as e:  # noqa: BLE001  one bad HRSA row must not take the whole site down
            failed += 1
            print(f"warning: skipped {path}: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        yield path, page
    if failed > max_fail * len(jobs):
        raise SystemExit(f"Refusing to build: {failed} of {len(jobs)} pages failed to render")


# ---------------------------------------------------------------- sitemap, file limit, build

def page_urls(paths):
    return [BASE + "/"] + [BASE + "/" + p[: -len("index.html")] for p in paths]


def _urlset(urls):
    locs = "".join(f"<url><loc>{esc(u, quote=False)}</loc></url>\n" for u in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{locs}</urlset>\n')


def sitemap_files(urls, max_urls=SITEMAP_MAX):
    """Yield (file name, xml): one sitemap.xml, or a sitemap index plus sitemap-N.xml files."""
    if len(urls) <= max_urls:
        yield "sitemap.xml", _urlset(urls)
        return
    chunks = [urls[i:i + max_urls] for i in range(0, len(urls), max_urls)]
    locs = "".join(f"<sitemap><loc>{BASE}/sitemap-{i}.xml</loc></sitemap>\n" for i in range(1, len(chunks) + 1))
    yield "sitemap.xml", ('<?xml version="1.0" encoding="UTF-8"?>\n'
                          f'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{locs}</sitemapindex>\n')
    for i, chunk in enumerate(chunks, start=1):
        yield f"sitemap-{i}.xml", _urlset(chunk)


def count_files(root) -> int:
    return sum(len(files) for _, _, files in os.walk(root))


def check_file_limit(root, limit=FILE_LIMIT) -> int:
    n = count_files(root)
    if n > limit:
        raise SystemExit(f"{root} has {n} files; Cloudflare Pages allows {limit}. Refusing to publish.")
    return n


def choose_langs(existing: int, pages_per_lang: int, limit=FILE_LIMIT, headroom=10):
    """Spanish pages double the count; drop them rather than break the deploy."""
    if existing + 2 * pages_per_lang + headroom <= limit:
        return ("en", "es")
    return ("en",)


def clean(public: Path):
    for d in GENERATED_DIRS:
        shutil.rmtree(public / d, ignore_errors=True)
    for f in public.glob("sitemap*.xml"):
        f.unlink()


def build(public: Path, sites, pricing, cities_index, built=None, services=None):
    public = Path(public)
    clean(public)
    plan = Plan(sites, cities_index)
    langs = choose_langs(count_files(public), plan.pages_per_lang())
    if langs == ("en",):
        print("warning: Spanish pages skipped; they would pass the Cloudflare file limit")
    paths, size = [], 0
    for rel, page in render_pages(sites, pricing, cities_index, langs=langs, built=built, plan=plan,
                                  services=services):
        out = public / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        data = page.encode("utf-8")
        out.write_bytes(data)
        paths.append(rel)
        size += len(data)
    for name, xml in sitemap_files(page_urls(paths)):
        (public / name).write_text(xml, encoding="utf-8")
    print(f"Wrote {len(paths)} pages ({'+'.join(langs)}, {size / 1e6:.1f} MB); "
          f"{count_files(public)} files in {public} (limit {FILE_LIMIT})")
    return paths


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--check-files":
        print(f"OK: {check_file_limit(sys.argv[2])} files (limit {FILE_LIMIT})")
    else:
        raise SystemExit(__doc__)
