"""sweep.sh: per state crawl -> agent -> transcribe -> verify, waits out usage limits (exit 3), retries dropped
connections soon (exit 4, up to SWEEP_NET_TRIES times), and is resumable via done_<ST> markers.

The pipeline scripts are replaced by a fake interpreter (SWEEP_PY) that logs each call and exits with scripted codes."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.pricing._paths import ROOT

SWEEP = ROOT / "scripts" / "pricing" / "sweep.sh"
FAKE = r"""#!/bin/bash
# fake python3: log the script name, exit with the next scripted code for it (default 0)
name=$(basename "$1" .py)
echo "$name $*" >> "$FAKE_DIR/calls"
f="$FAKE_DIR/codes_$name"
if [ -s "$f" ]; then code=$(head -1 "$f"); tail -n +2 "$f" > "$f.t"; mv "$f.t" "$f"; exit "$code"; fi
exit 0
"""


class Sweep(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        fake = self.dir / "fakepy"
        fake.write_text(FAKE)
        fake.chmod(0o755)
        self.env = {**os.environ, "SWEEP_PY": str(fake), "FAKE_DIR": str(self.dir), "SWEEP_DIR": str(self.dir / "sweep"),
                    "SWEEP_WAIT": "999", "SWEEP_NET_WAIT": "0", "SWEEP_NET_TRIES": "3"}

    def tearDown(self):
        self.tmp.cleanup()

    def codes(self, step, *codes):
        (self.dir / f"codes_{step}").write_text("".join(f"{c}\n" for c in codes))

    def run_sweep(self, *states):
        p = subprocess.run(["bash", str(SWEEP), *states], env=self.env, capture_output=True, text=True, timeout=30)
        calls = (self.dir / "calls").read_text().splitlines() if (self.dir / "calls").exists() else []
        return p, [c.split()[0] for c in calls]

    def test_four_steps_in_order_then_done(self):
        p, calls = self.run_sweep("ZZ")
        self.assertEqual(calls, ["discover", "agent_discover", "transcribe", "verify"])
        self.assertTrue((self.dir / "sweep" / "done_ZZ").exists())
        self.assertIn("--state ZZ", (self.dir / "calls").read_text().splitlines()[-1])

    def test_network_failure_retries_soon(self):
        self.codes("agent_discover", 4, 4, 0)  # SWEEP_WAIT=999 would time the test out if used
        p, calls = self.run_sweep("ZZ")
        self.assertEqual(calls.count("agent_discover"), 3)
        self.assertIn("network", p.stdout)
        self.assertTrue((self.dir / "sweep" / "done_ZZ").exists())

    def test_network_failure_gives_up_after_the_limit(self):
        self.codes("transcribe", 4, 4, 4)
        p, calls = self.run_sweep("ZZ", "YY")
        self.assertEqual(calls.count("transcribe"), 3 + 1)  # 3 tries for ZZ, then YY runs
        self.assertTrue((self.dir / "sweep" / "failed_ZZ").exists())
        self.assertFalse((self.dir / "sweep" / "done_ZZ").exists())
        self.assertTrue((self.dir / "sweep" / "done_YY").exists())

    def test_verify_failure_marks_state_failed(self):
        self.codes("verify", 1)
        p, calls = self.run_sweep("ZZ")
        self.assertTrue((self.dir / "sweep" / "failed_ZZ").exists())

    def test_done_states_are_skipped(self):
        (self.dir / "sweep").mkdir()
        (self.dir / "sweep" / "done_ZZ").touch()
        p, calls = self.run_sweep("ZZ")
        self.assertEqual(calls, [])
        self.assertIn("skip ZZ", p.stdout)


if __name__ == "__main__":
    unittest.main()
