"""verify.py: after transcription, every draft of a state gets autofix plus one verifier-model check against its
cached source. The model may only propose four kinds of fix; anything else, or a fix that doesn't fit, sends the
draft to a person. Results land in pricing/reviews/<ST>-verify.json, notes in .cache/pricing/triage_<ST>/, and
everything a person must decide in pricing/reviews/queue.md. Nothing is approved or published here."""
import contextlib
import copy
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from tests.pricing import _paths  # noqa: F401
from tests.pricing.fixtures import VERIFIED_046560
from backends import BackendError, UsageLimitReached
import verify

TODAY = date(2026, 12, 16)


def draft(oid, **over):
    rec = copy.deepcopy(VERIFIED_046560)
    for k in ("verified_by", "verified_on", "revised", "revision_note", "review_method", "review_sample"):
        rec.pop(k, None)
    rec.update(oid=oid, organization=f"Org {oid}", status="draft", **over)
    return rec


def answer(verdict="APPROVE", reason="Every amount matches the source.", fixes=(), notes="", **extra):
    return {"output": {"verdict": verdict, "reason": reason, "fixes": list(fixes), "notes": notes, **extra},
            "cost_usd": 0.05}


class FakeAgent:
    """Answers per OID (found in the prompt); records prompts. An exception instance is raised instead."""

    def __init__(self, answers=None, default=None):
        self.answers = answers or {}
        self.default = default or answer()
        self.prompts = []

    def __call__(self, prompt, schema):
        self.prompts.append(prompt)
        oid = next((o for o in self.answers if f"oid {o}" in prompt), None)
        a = self.answers.get(oid, self.default)
        if isinstance(a, list):
            a = a.pop(0)
        if isinstance(a, Exception):
            raise a
        return copy.deepcopy(a)


class Tree:
    def __init__(self, drafts=("100001", "100002"), concerns=("100002",), no_draft=(), no_source=()):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for d in ("drafts", "data", "reports", "reviews", "rejected"):
            (self.root / "pricing" / d).mkdir(parents=True)
        cdir = self.root / ".cache" / "pricing" / "candidates"
        cdir.mkdir(parents=True)
        results = []
        for oid in drafts:
            self.write_draft(draft(oid))
            if oid not in no_source:
                f = self.root / ".cache" / "pricing" / "docs" / oid / "abc.pdf"
                f.parent.mkdir(parents=True)
                f.write_bytes(b"%PDF-1.4 fake")
                (cdir / f"{oid}.json").write_text(json.dumps({"oid": oid, "docs": [
                    {"url": VERIFIED_046560["source_url"], "file": f".cache/pricing/docs/{oid}/abc.pdf"}]}))
            cons = [{"oid": oid, "code": "no_effective_date", "message": f"No effective date printed for {oid}."}] \
                if oid in concerns else []
            results.append({"oid": oid, "organization": f"Org {oid}", "status": "concerns" if cons else "clean",
                            "concerns": cons, "draft_path": f"pricing/drafts/{oid}.json"})
        for oid in no_draft:
            results.append({"oid": oid, "organization": f"Org {oid}", "status": "concerns", "draft_path": None,
                            "concerns": [{"oid": oid, "code": "invalid_record", "message": "tiers must increase"}]})
        results.append({"oid": "300001", "organization": "No doc", "status": "no_document", "concerns": [],
                        "draft_path": None})
        (self.root / "pricing" / "reports" / "2026-12-15-ZZ.json").write_text(
            json.dumps({"scope": "ZZ", "date": "2026-12-15", "results": results}))

    def write_draft(self, rec):
        (self.root / "pricing" / "drafts" / f"{rec['oid']}.json").write_text(json.dumps(rec, indent=2))

    def read_draft(self, oid):
        return json.loads((self.root / "pricing" / "drafts" / f"{oid}.json").read_text())

    def run(self, agent, fresh=False):
        with contextlib.redirect_stdout(io.StringIO()):
            code = verify.verify_state(self.root, "ZZ", agent, TODAY, fresh=fresh)
        out = json.loads((self.root / "pricing" / "reviews" / "ZZ-verify.json").read_text())
        return code, out

    def close(self):
        self.tmp.cleanup()


class Base(unittest.TestCase):
    def tree(self, **kw):
        t = Tree(**kw)
        self.addCleanup(t.close)
        return t


class Verdicts(Base):
    def test_clean_draft_is_approved_and_left_unchanged(self):
        t = self.tree()
        before = t.read_draft("100001")
        code, out = t.run(FakeAgent())
        self.assertEqual(code, 0)
        r = out["results"]["100001"]
        self.assertEqual(r["verdict"], "APPROVE")
        self.assertEqual((r["autofixes"], r["fixes"]), ([], []))
        self.assertEqual(t.read_draft("100001"), before)
        self.assertEqual(out["state"], "ZZ")
        self.assertIsNone(out["published"])
        self.assertTrue((t.root / ".cache" / "pricing" / "triage_ZZ" / "100001.md").exists())

    def test_autofix_turns_an_approve_into_fixed_and_rewrites_the_draft(self):
        t = self.tree()
        rec = t.read_draft("100001")
        rec["tiers"][-1]["max_fpg"] = 199
        t.write_draft(rec)
        _, out = t.run(FakeAgent())
        r = out["results"]["100001"]
        self.assertEqual(r["verdict"], "FIXED")
        self.assertEqual(len(r["autofixes"]), 1)
        self.assertEqual(t.read_draft("100001")["tiers"][-1]["max_fpg"], 200)

    def test_autofix_runs_before_the_model_sees_the_draft(self):
        t = self.tree()
        rec = t.read_draft("100001")
        rec["tiers"][-1]["max_fpg"] = 199.99
        t.write_draft(rec)
        agent = FakeAgent()
        t.run(agent)
        p = next(p for p in agent.prompts if "oid 100001" in p)
        self.assertNotIn("199.99", p)

    def test_model_fixes_of_the_four_kinds_are_applied(self):
        t = self.tree()
        rec = t.read_draft("100001")
        rec["tiers"][2]["max_fpg"] = 166
        t.write_draft(rec)
        fixes = [{"op": "set_unit", "row": 2, "item_prefix": "Initial Dental", "unit": "exam only; x-rays extra"},
                 {"op": "null_cells", "row": 6, "item_prefix": "Chronic Care", "tiers": [2, 3]},
                 {"op": "demote_primary", "row": 3, "item_prefix": "Initial Dental"},
                 {"op": "set_tier_max", "tier": 2, "value": 167}]
        _, out = t.run(FakeAgent({"100001": answer("FIXED", "Units and a blank needed.", fixes)}))
        r = out["results"]["100001"]
        self.assertEqual(r["verdict"], "FIXED")
        self.assertEqual(len(r["fixes"]), 4)
        d = t.read_draft("100001")
        self.assertEqual(d["fees"][2]["unit"], "exam only; x-rays extra")
        self.assertEqual(d["fees"][6]["amounts"], [6, 7, None, None])
        self.assertNotIn("primary", d["fees"][3])
        self.assertEqual(d["tiers"][2]["max_fpg"], 167)

    def test_fixed_without_any_fix_is_an_approve(self):
        t = self.tree()
        _, out = t.run(FakeAgent({"100001": answer("FIXED")}))
        self.assertEqual(out["results"]["100001"]["verdict"], "APPROVE")

    def test_approve_with_fixes_is_fixed(self):
        t = self.tree()
        fixes = [{"op": "set_unit", "row": 0, "item_prefix": "Medical", "unit": "per visit; labs extra"}]
        _, out = t.run(FakeAgent({"100001": answer("APPROVE", fixes=fixes)}))
        self.assertEqual(out["results"]["100001"]["verdict"], "FIXED")

    def test_reject_and_needs_human_pass_through_and_reach_the_queue(self):
        t = self.tree()
        agent = FakeAgent({"100001": answer("REJECT", "Expired 2023 schedule."),
                           "100002": answer("NEEDS_HUMAN", "No income ranges printed.")})
        _, out = t.run(agent)
        self.assertEqual(out["results"]["100001"]["verdict"], "REJECT")
        self.assertEqual(out["results"]["100002"]["verdict"], "NEEDS_HUMAN")
        q = (t.root / "pricing" / "reviews" / "queue.md").read_text()
        self.assertIn("100001", q)
        self.assertIn("Expired 2023 schedule.", q)
        self.assertIn("No income ranges printed.", q)
        self.assertIn("triage_ZZ/100002.md", q)


class UnsafeFixes(Base):
    def check_needs_human(self, fixes, why):
        t = self.tree()
        before = t.read_draft("100001")
        _, out = t.run(FakeAgent({"100001": answer("FIXED", fixes=fixes)}))
        r = out["results"]["100001"]
        self.assertEqual(r["verdict"], "NEEDS_HUMAN", why)
        self.assertEqual(t.read_draft("100001"), before, why)  # none of the model's fixes were applied
        self.assertIn("100001", (t.root / "pricing" / "reviews" / "queue.md").read_text())

    def test_unknown_op(self):
        self.check_needs_human([{"op": "set_amounts", "row": 0, "item_prefix": "Medical", "amounts": [1, 2, 3, 4]}],
                               "changing a number is never allowed")

    def test_item_prefix_mismatch(self):
        self.check_needs_human([{"op": "set_unit", "row": 0, "item_prefix": "Dental", "unit": "x"}],
                               "row index and item must agree")

    def test_tier_bound_moved_more_than_one(self):
        self.check_needs_human([{"op": "set_tier_max", "tier": 1, "value": 150}], "only a round-up within 1")

    def test_tier_bound_moved_down(self):
        self.check_needs_human([{"op": "set_tier_max", "tier": 2, "value": 166}], "never down")

    def test_cell_index_out_of_range(self):
        self.check_needs_human([{"op": "null_cells", "row": 0, "item_prefix": "Medical", "tiers": [9]}], "bad index")

    def test_one_bad_fix_blocks_the_good_ones(self):
        self.check_needs_human([{"op": "set_unit", "row": 0, "item_prefix": "Medical", "unit": "ok"},
                                {"op": "set_unit", "row": 99, "item_prefix": "X", "unit": "bad"}], "all or nothing")

    def test_empty_unit(self):
        self.check_needs_human([{"op": "set_unit", "row": 0, "item_prefix": "Medical", "unit": "  "}], "empty unit")


class Coverage(Base):
    def test_concern_without_a_draft_goes_to_the_queue_without_a_model_call(self):
        t = self.tree(no_draft=("100009",))
        agent = FakeAgent()
        _, out = t.run(agent)
        r = out["results"]["100009"]
        self.assertEqual(r["verdict"], "NEEDS_HUMAN")
        self.assertIn("no draft", r["reason"].lower())
        self.assertFalse(any("oid 100009" in p for p in agent.prompts))
        self.assertIn("100009", (t.root / "pricing" / "reviews" / "queue.md").read_text())

    def test_already_published_or_rejected_orgs_are_skipped(self):
        """Running verify on a state reviewed before the verify step existed: drafts approved by hand are in
        pricing/data, rejected ones in pricing/rejected. Neither is a 'no draft' case for the queue."""
        t = self.tree(drafts=("100001",), no_draft=("100008", "100009"))
        (t.root / "pricing" / "data" / "100008.json").write_text("{}")
        (t.root / "pricing" / "rejected" / "100009.json").write_text("{}")
        _, out = t.run(FakeAgent())
        self.assertNotIn("100008", out["results"])
        self.assertNotIn("100009", out["results"])
        self.assertIn("100001", out["results"])
        self.assertNotIn("100008", (t.root / "pricing" / "reviews" / "queue.md").read_text())

    def test_no_cached_source_goes_to_a_person(self):
        t = self.tree(no_source=("100001",))
        agent = FakeAgent()
        _, out = t.run(agent)
        self.assertEqual(out["results"]["100001"]["verdict"], "NEEDS_HUMAN")
        self.assertFalse(any("oid 100001" in p for p in agent.prompts))

    def test_no_document_results_are_not_verified(self):
        t = self.tree()
        _, out = t.run(FakeAgent())
        self.assertNotIn("300001", out["results"])

    def test_prompt_carries_the_draft_the_concerns_and_the_source(self):
        t = self.tree()
        agent = FakeAgent()
        t.run(agent)
        p = next(p for p in agent.prompts if "oid 100002" in p)
        self.assertIn("No effective date printed for 100002.", p)
        self.assertIn(str(t.root / ".cache" / "pricing" / "docs" / "100002" / "abc.pdf"), p)
        self.assertIn('"Chronic Care Management"', p)
        self.assertIn("fees[6]", p)
        for op in ("set_unit", "null_cells", "demote_primary", "set_tier_max"):
            self.assertIn(op, p)
        self.assertIn("never change", p.lower())

    def test_schema_allows_only_the_four_ops_and_verdicts(self):
        s = verify.VERIFY_SCHEMA
        self.assertEqual(set(s["properties"]["verdict"]["enum"]),
                         {"APPROVE", "FIXED", "NEEDS_HUMAN", "REJECT", "CONTACT", "SCHEMA_GAP"})
        self.assertEqual(set(s["properties"]["fixes"]["items"]["properties"]["op"]["enum"]),
                         {"set_unit", "null_cells", "demote_primary", "set_tier_max"})


class Resume(Base):
    def test_second_run_skips_verified_drafts(self):
        t = self.tree()
        t.run(FakeAgent())
        agent = FakeAgent()
        _, out = t.run(agent)
        self.assertEqual(agent.prompts, [])
        self.assertEqual(len(out["results"]), 2)

    def test_changed_draft_is_verified_again(self):
        t = self.tree()
        t.run(FakeAgent())
        rec = t.read_draft("100001")
        rec["notes"] = "re-transcribed"
        t.write_draft(rec)
        agent = FakeAgent()
        t.run(agent)
        self.assertEqual(len(agent.prompts), 1)

    def test_fresh_verifies_everything_again(self):
        t = self.tree()
        t.run(FakeAgent())
        agent = FakeAgent()
        t.run(agent, fresh=True)
        self.assertEqual(len(agent.prompts), 2)

    def test_usage_limit_saves_progress_and_exits_3(self):
        t = self.tree()
        code, out = t.run(FakeAgent({"100002": UsageLimitReached("5-hour limit reached")}))
        self.assertEqual(code, 3)
        self.assertIn("100001", out["results"])
        self.assertNotIn("100002", out["results"])

    def test_network_errors_in_a_row_exit_4(self):
        t = self.tree(drafts=("100001", "100002", "100003"), concerns=())
        err = BackendError("API Error: Connection dropped (ECONNRESET)")
        code, out = t.run(FakeAgent(default=err))
        self.assertEqual(code, 4)
        self.assertEqual(out["results"], {})

    def test_a_single_error_is_recorded_and_retried_next_run(self):
        t = self.tree()
        code, out = t.run(FakeAgent({"100001": BackendError("claude returned no structured output")}))
        self.assertEqual(code, 0)
        self.assertEqual(out["results"]["100001"]["verdict"], "ERROR")
        agent = FakeAgent()
        _, out = t.run(agent)
        self.assertEqual(len(agent.prompts), 1)
        self.assertEqual(out["results"]["100001"]["verdict"], "APPROVE")


class Rules(Base):
    """The six standing rules the owner approved (2026-12-15) settle the recurring judgment calls."""

    def test_rule1_printed_end_date_passed_is_rejected_even_if_the_model_approves(self):
        t = self.tree()
        _, out = t.run(FakeAgent({"100001": answer("APPROVE", expires="2026-01-31")}))
        r = out["results"]["100001"]
        self.assertEqual(r["verdict"], "REJECT")
        self.assertIn("expired; re-check next sweep", r["reason"])

    def test_tiers_ending_below_200_percent_become_contact_even_if_the_model_approves(self):
        """The site shows full charge above the last tier, so a schedule printed only up to 100% would tell
        everyone at 101-200% they get no discount. Ask the center instead."""
        t = self.tree()
        rec = t.read_draft("100001")
        rec["tiers"] = rec["tiers"][:1]
        rec["tiers"][0]["max_fpg"] = 100
        for f in rec["fees"]:
            f["amounts"] = f["amounts"][:1]
        t.write_draft(rec)
        _, out = t.run(FakeAgent({"100001": answer("APPROVE")}))
        r = out["results"]["100001"]
        self.assertEqual(r["verdict"], "CONTACT")
        self.assertIn("200%", r["reason"])

    def test_rule1_end_date_still_ahead_is_fine(self):
        t = self.tree()
        _, out = t.run(FakeAgent({"100001": answer("APPROVE", expires="2027-01-31")}))
        self.assertEqual(out["results"]["100001"]["verdict"], "APPROVE")

    def test_rule2_old_but_within_three_years_is_approved(self):
        t = self.tree()
        rec = t.read_draft("100001")
        rec.update(effective="2024-02-01", fpg_year=2024)
        t.write_draft(rec)
        _, out = t.run(FakeAgent())
        self.assertEqual(out["results"]["100001"]["verdict"], "APPROVE")

    def test_rule2_older_than_three_years_is_rejected_as_stale(self):
        t = self.tree()
        rec = t.read_draft("100001")
        rec.update(effective="2022-01-15", fpg_year=2022)
        t.write_draft(rec)
        _, out = t.run(FakeAgent())
        r = out["results"]["100001"]
        self.assertEqual(r["verdict"], "REJECT")
        self.assertIn("stale; re-check next sweep", r["reason"])

    def test_rule3_special_program_reject_passes_through(self):
        t = self.tree()
        _, out = t.run(FakeAgent({"100001": answer("REJECT", "Ryan White Part C scale, not the general schedule.")}))
        self.assertEqual(out["results"]["100001"]["verdict"], "REJECT")

    def test_rule4_contact_carries_what_to_ask(self):
        t = self.tree()
        _, out = t.run(FakeAgent({"100001": answer("CONTACT", "Levels A-D priced, no income ranges.",
                                                   ask="the income (FPL) range for each level A-D")}))
        r = out["results"]["100001"]
        self.assertEqual(r["verdict"], "CONTACT")
        self.assertEqual(r["ask"], "the income (FPL) range for each level A-D")

    def test_rule5_partly_clear_schedule_is_published_with_blanks(self):
        t = self.tree()
        fixes = [{"op": "null_cells", "row": 0, "item_prefix": "Medical", "tiers": [1, 2, 3]},
                 {"op": "set_unit", "row": 0, "item_prefix": "Medical",
                  "unit": "levels 2-4 add a % of the visit cost; ask the center"}]
        _, out = t.run(FakeAgent({"100001": answer("FIXED", fixes=fixes)}))
        self.assertEqual(out["results"]["100001"]["verdict"], "FIXED")
        self.assertEqual(t.read_draft("100001")["fees"][0]["amounts"], [36, None, None, None])

    def test_rule5_nothing_clear_left_becomes_contact(self):
        t = self.tree()
        rec = t.read_draft("100001")
        fixes = [{"op": "null_cells", "row": i, "item_prefix": f["item"][:10], "tiers": [0, 1, 2, 3]}
                 for i, f in enumerate(rec["fees"])]
        _, out = t.run(FakeAgent({"100001": answer("FIXED", fixes=fixes)}))
        r = out["results"]["100001"]
        self.assertEqual(r["verdict"], "CONTACT")
        self.assertTrue(r["ask"])

    def test_rule6_schema_gap(self):
        t = self.tree()
        _, out = t.run(FakeAgent({"100001": answer("SCHEMA_GAP", "Separate 'No income' column cheaper than 1-100%.")}))
        self.assertEqual(out["results"]["100001"]["verdict"], "SCHEMA_GAP")

    def test_prompt_states_the_rules(self):
        t = self.tree()
        agent = FakeAgent()
        t.run(agent)
        p = agent.prompts[0]
        for needle in ("Title X", "Ryan White", "CONTACT", "SCHEMA_GAP", "3 years", "expires"):
            self.assertIn(needle, p)


class Queue(Base):
    def test_queue_groups_by_decision_kind(self):
        t = self.tree(drafts=("100001", "100002", "100003", "100004"), concerns=())
        agent = FakeAgent({"100001": answer("CONTACT", "No income ranges.", ask="income range per level"),
                           "100002": answer("SCHEMA_GAP", "No-income column."),
                           "100003": answer("NEEDS_HUMAN", "Two copies disagree on every row."),
                           "100004": answer("REJECT", "Title X family planning scale.")})
        t.run(agent)
        q = (t.root / "pricing" / "reviews" / "queue.md").read_text()
        heads = [l for l in q.splitlines() if l.startswith("## ")]
        self.assertEqual([h.split(" (")[0] for h in heads],
                         ["## Contact the center", "## Schema gaps", "## Needs human", "## Rejected"])
        sec = {h.split(" (")[0]: q.split(h)[1].split("\n## ")[0] for h in heads}
        self.assertIn("100001", sec["## Contact the center"])
        self.assertIn("income range per level", sec["## Contact the center"])
        self.assertIn("100002", sec["## Schema gaps"])
        self.assertIn("100003", sec["## Needs human"])
        self.assertIn("100004", sec["## Rejected"])
        self.assertIn("re-check", sec["## Rejected"].lower())

    def test_queue_drops_items_once_published_or_rejected(self):
        t = self.tree()
        t.run(FakeAgent(default=answer("NEEDS_HUMAN", "Ask the center.")))
        (t.root / "pricing" / "rejected" / "100001.json").write_text("{}")
        (t.root / "pricing" / "data" / "100002.json").write_text("{}")
        verify.write_queue(t.root)
        q = (t.root / "pricing" / "reviews" / "queue.md").read_text()
        self.assertNotIn("100001", q)
        self.assertNotIn("100002", q)


if __name__ == "__main__":
    unittest.main()
