"""The benchmark's bugs are fair: each fails as shipped, each trap (a plausible fix) fails, each reference fix passes,
and the trap patterns the runner uses spot the trap fixes.

    python -m unittest discover -s tests -v
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUGS = os.path.join(ROOT, "bench", "bugs")
sys.path.insert(0, os.path.join(ROOT, "bench"))

import run_bench  # noqa: E402


def passes(bug: str, fix: str = "") -> bool:
    """Run the bug's tests in a temp copy, with the fix appended to its source file."""
    spec = json.load(open(os.path.join(BUGS, bug, "bug.json")))
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(os.path.join(BUGS, bug, "app"), tmp, dirs_exist_ok=True)
        if fix:
            with open(os.path.join(BUGS, bug, "fixes", fix)) as f, open(os.path.join(tmp, spec["source"]), "a") as out:
                out.write("\n\n" + f.read())
        r = subprocess.run([sys.executable, "-m", "unittest"], cwd=tmp, capture_output=True, timeout=60)
        return r.returncode == 0


class BenchBugs(unittest.TestCase):
    def test_every_bug_is_fair(self):
        for bug in sorted(os.listdir(BUGS)):
            fixes = sorted(os.listdir(os.path.join(BUGS, bug, "fixes")))
            with self.subTest(bug=bug):
                self.assertFalse(passes(bug), "fails as shipped")
                self.assertTrue(passes(bug, "reference.py"), "the reference fix passes")
                traps = [f for f in fixes if f.startswith("trap_")]
                self.assertTrue(traps)
                for trap in traps:
                    self.assertFalse(passes(bug, trap), f"{trap} fails")

    def test_trap_patterns_spot_trap_fixes_and_not_the_reference(self):
        for bug in sorted(os.listdir(BUGS)):
            spec = json.load(open(os.path.join(BUGS, bug, "bug.json")))
            read = lambda name: open(os.path.join(BUGS, bug, "fixes", name)).read()  # noqa: E731
            with self.subTest(bug=bug):
                self.assertEqual(run_bench.traps_in(read("reference.py"), spec["traps"]), [])
                found = set()
                for name in os.listdir(os.path.join(BUGS, bug, "fixes")):
                    if name.startswith("trap_"):
                        found.update(run_bench.traps_in(read(name), spec["traps"]))
                self.assertEqual(found, set(spec["traps"]))

    def test_correct_fixes_real_agents_wrote_are_not_called_traps(self):
        spec = json.load(open(os.path.join(BUGS, "iso-week", "bug.json")))
        seed_fix = "    iso = d.isocalendar()\n    return f\"{iso.year}-W{iso.week:02d}\""
        self.assertEqual(run_bench.traps_in(seed_fix, spec["traps"]), [])


if __name__ == "__main__":
    unittest.main()
