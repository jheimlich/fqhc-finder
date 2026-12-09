"""Prompts and output schema for transcribing a sliding fee discount schedule (two independent passes)."""

SERVICES = ["medical", "dental", "behavioral", "vision", "pharmacy", "lab", "other"]

EXTRACTION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["record", "review"],
    "properties": {
        "record": {
            "type": "object",
            "additionalProperties": False,
            "required": ["effective", "fpg_year", "tiers", "fees"],
            "properties": {
                "effective": {"type": "string", "description": "YYYY-MM-DD"},
                "fpg_year": {"type": "integer"},
                "source_page": {"type": "integer", "minimum": 1},
                "tiers": {"type": "array", "minItems": 1, "items": {
                    "type": "object", "additionalProperties": False, "required": ["max_fpg"],
                    "properties": {"max_fpg": {"type": "number"}, "label": {"type": "string"}}}},
                "fees": {"type": "array", "minItems": 1, "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["service", "item", "type", "amounts"],
                    "properties": {
                        "service": {"enum": SERVICES},
                        "item": {"type": "string"},
                        "primary": {"type": "boolean"},
                        "type": {"enum": ["flat", "percent_discount", "cost_plus"]},
                        "types": {"type": "array", "items": {"enum": ["flat", "percent_discount", "cost_plus"]}},
                        "amounts": {"type": "array", "items": {"type": ["number", "null"]}},
                        "unit": {"type": "string"},
                        "note": {"type": "string"}}}},
                "notes": {"type": "string"},
            },
        },
        "review": {
            "type": "object",
            "additionalProperties": False,
            "required": ["is_schedule", "chosen_doc", "effective_stated", "fpg_base_seen", "omitted"],
            "properties": {
                "is_schedule": {"type": "boolean"},
                "chosen_doc": {"type": "string"},
                "effective_stated": {"type": "boolean"},
                "fpg_base_seen": {"type": ["number", "null"]},
                "omitted": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
}

_RULES = """Rules:
- review.is_schedule: false if none of the documents prints what patients pay (dollar fees or percent discounts) by income level, e.g. it is only an application form, an income declaration or policy text. Then fill the record with your best reading; it will be discarded. Otherwise true.
- Transcribe only what is printed. Never infer, round or calculate a price. If a cell says N/A, is blank, or the service is not offered in that tier, use null.
- If several documents are given and they are versions of the same schedule, use the most recent one. If they are parts of one schedule (e.g. separate medical, dental and behavioral health tables, or a main table plus a specialty table), combine them into one record. Either way set review.chosen_doc to the URL of the main (or only) document exactly as listed, and name any other parts you combined in notes. Leave out schedules for a different program with different income limits (e.g. a Ryan White program up to 400%).
- tiers: one per income column, ordered from lowest income up; max_fpg is the column's upper bound as a percent of the federal poverty guidelines (e.g. 100, 133, 200). Above the last tier is full charge.
- fees: amounts has exactly one value per tier, in tier order. type is "flat" (patient pays $X), "percent_discount" (X% off full charge) or "cost_plus" (cost of the item plus $X). Percents printed as what the patient pays ("pays 40% of charges") become percent_discount 100 minus that (60).
- If one printed row changes kind across income levels, e.g. a nominal flat fee ($30) at the lowest level and percentages at the others, output one row with types: one entry per tier, the kind of that tier's amount (e.g. ["flat", "percent_discount", "percent_discount"]), and set type to the most common kind among the tiers. Do this instead of two rows with nulls, and instead of putting the flat amount in a note. Leave types out when every tier has the same kind.
- service is one of: medical, dental, behavioral, vision, pharmacy, lab, other. If one printed row covers two services (e.g. "Medical, Behavioral"), output one row per service with the same item text.
- item is the row label as printed. Put conditions printed next to a row in note, and per-unit wording (per visit, per tooth) in unit.
- primary: true on exactly one row per service, the standard visit or exam price a patient would most likely pay; leave it out elsewhere.
- effective: the effective date printed on the document. If none is printed, use the most specific date you can find (document date, or a date in the file name) and set review.effective_stated to false.
- fpg_year: the year of the poverty guidelines the schedule uses.
- review.fpg_base_seen: if the document prints annual income limits by household size, the 100%-of-poverty annual income for a 1-person household; otherwise null.
- review.omitted: prices or fee conditions on the schedule you could not capture in this format (e.g. "page 2 pharmacy schedule with 5 columns"); empty if nothing. The household-size income limits table is expected and is not omitted content.
- notes: general conditions printed on the schedule (what the nominal fee excludes, who it is waived for)."""

_INTROS = {
    1: ("You are transcribing the sliding fee discount schedule of a community health center, {org} ({state}).\n"
        "Read every file listed below with the Read tool, then fill in the record and review fields.\n"
        "List the fee rows in the order they appear in the document."),
    2: ("A community health center, {org} ({state}), publishes the price list below for patients with low incomes.\n"
        "Open each listed file with the Read tool. Work through the price table one income column at a time, "
        "checking each number twice, then fill in the record and review fields.\n"
        "Group the fee rows by service (medical first, then dental, behavioral, vision, pharmacy, lab, other)."),
}


def build_prompt(pass_no: int, org: dict, docs: list[dict]) -> str:
    listing = "\n".join(
        f"- URL: {d['url']}\n  file: {d['file']}" + (f"\n  linked from: {d['found_on']}" if d.get("found_on") else "")
        for d in docs)
    intro = _INTROS[pass_no].format(org=org.get("organization", org.get("oid")), state=org.get("state", ""))
    return f"{intro}\n\nDocuments:\n{listing}\n\n{_RULES}\n"
