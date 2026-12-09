import unittest

from tests.pricing import _paths  # noqa: F401
import discover


class CarryAgentEntries(unittest.TestCase):
    def test_discover_rerun_keeps_agent_docs(self):
        old = {"oid": "1", "candidates": [{"url": "https://a.org/old.pdf", "score": 12}],
               "docs": [{"url": "https://a.org/old.pdf", "file": "f0", "bytes": 1},
                        {"url": "https://cdn.x/s.pdf", "file": "f1", "bytes": 9, "via": "agent",
                         "found_on": "https://a.org/b"}]}
        new = {"oid": "1", "candidates": [{"url": "https://a.org/fresh.pdf", "score": 15}],
               "docs": [{"url": "https://a.org/fresh.pdf", "file": "f2", "bytes": 3}]}
        out = discover.carry_agent_entries(old, new)
        urls = [d["url"] for d in out["docs"]]
        self.assertEqual(urls, ["https://a.org/fresh.pdf", "https://cdn.x/s.pdf"])
        self.assertNotIn("https://a.org/old.pdf", urls)

    def test_crawler_copy_wins_over_agent_copy_of_same_url(self):
        old = {"docs": [{"url": "https://a.org/s.pdf", "file": "agent", "via": "agent"}]}
        new = {"docs": [{"url": "https://a.org/s.pdf", "file": "crawler"}]}
        self.assertEqual([d["file"] for d in discover.carry_agent_entries(old, new)["docs"]], ["crawler"])

    def test_discover_rerun_keeps_not_schedule(self):
        old = {"docs": [{"url": "u", "file": "f"}], "not_schedule": ["u"]}
        new = {"docs": [{"url": "u", "file": "f"}]}
        self.assertEqual(discover.carry_agent_entries(old, new)["not_schedule"], ["u"])

    def test_no_old_file(self):
        new = {"docs": [{"url": "u", "file": "f"}]}
        self.assertEqual(discover.carry_agent_entries({}, new), new)


if __name__ == "__main__":
    unittest.main()
