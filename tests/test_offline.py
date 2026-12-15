"""The PS-05 flow end to end with a fake Geniffy client: no key, no network.

    python -m unittest discover -s tests -v
"""
import io
import os
import shutil
import sys
import unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "demo"))

import agent  # noqa: E402
from teammem import memory  # noqa: E402
from tests.fake_geniffy import FakeGeniffy  # noqa: E402

SPACE = "team_offline_test"


class SharedMemoryFlow(unittest.TestCase):
    def setUp(self):
        self.fake = FakeGeniffy()
        memory._client = self.fake
        os.environ["GENIFFY_SPACE"] = SPACE
        self.runs = agent.RUNS
        agent.RUNS = os.path.join(ROOT, "demo", ".runs-test")

    def tearDown(self):
        memory._client = None
        shutil.rmtree(agent.RUNS, ignore_errors=True)
        agent.RUNS = self.runs

    def quiet(self, fn, *a, **k):
        with redirect_stdout(io.StringIO()):
            return fn(*a, **k)

    def test_fresh_agent_skips_dead_ends_and_counter_shows_savings(self):
        a = self.quiet(agent.solve, "agent-a", "Agent A", "Claude Code", agent.GeniffyMemory("Agent A"))
        self.assertEqual(a.tried, ["round-float", "decimal-from-float", "decimal-str-half-up"])
        self.assertEqual(a.fixed_by, "decimal-str-half-up")

        off = self.quiet(agent.solve, "agent-b-off", "Agent B", "Cursor", agent.NoMemory())
        on = self.quiet(agent.solve, "agent-b-on", "Agent B", "Cursor", agent.GeniffyMemory("Agent B"))

        self.assertEqual(off.fix_attempts, 3)            # memory off: repeats both dead ends
        self.assertEqual(on.fix_attempts, 1)             # memory on: straight to the working fix
        self.assertEqual(on.tried, ["decimal-str-half-up"])
        self.assertEqual(sorted(on.skipped), ["decimal-from-float", "round-float"])
        self.assertEqual(on.fixed_by, "decimal-str-half-up")
        self.assertIn("HANDOFF", on.briefing)           # B's briefing carried A's handoff

    def test_handoff_has_done_next_broken_and_replaces_the_last(self):
        memory.handoff(None, agent="A", done="d1", next="n1", broken="b1")
        memory.handoff(None, agent="B", done="d2", next="n2", broken="b2")
        rows = [r for r in self.fake.space(SPACE).rows if r["labels"].get("type") == "handoff"]
        self.assertEqual(len(rows), 1)
        for part in ("DONE: d2", "NEXT: n2", "BROKEN: b2"):
            self.assertIn(part, rows[0]["text"])

    def test_known_attempts_falls_back_to_exact_lookup(self):
        memory.record_attempt(None, bug="b", fix="x", result="failed", what="w", why="e", agent="A")
        space = self.fake.space(SPACE)
        space.search_full = lambda *a, **k: {"memories": [], "saved": [], "lessons": [], "episodes": [],
                                             "intentions": []}  # ranking missed it
        found = memory.known_attempts(None, bug="b", error="e", candidates=["x", "y"])
        self.assertEqual(found, {"x": {"result": "failed", "found_by": "lookup", "text": "DEAD END - do not retry: b / x"}})

    def test_fix_that_stops_working_is_corrected(self):
        self.quiet(agent.solve, "agent-a", "Agent A", "Claude Code", agent.GeniffyMemory("Agent A"))
        extra = [os.path.join(ROOT, "demo", "regression", "test_money_v2.py")]
        c = self.quiet(agent.solve, "agent-c", "Agent C", "Codex", agent.GeniffyMemory("Agent C"), extra_tests=extra)
        self.assertEqual(c.tried, ["decimal-str-half-up"])     # trusted memory first, dead ends still skipped
        self.assertIsNone(c.fixed_by)
        space = self.fake.space(SPACE)
        self.assertEqual(len(space.corrections), 1)
        self.assertIn("no longer works", space.corrections[0][1])
        found = memory.known_attempts(None, bug=agent.BUG, error="x", candidates=["decimal-str-half-up"])
        self.assertEqual(found["decimal-str-half-up"]["result"], "stopped_working")

    def test_forget_erases_the_team_space(self):
        memory.remember(None, "Decision: amounts are Decimal")
        memory.forget(None)
        self.assertEqual(self.fake.forgotten, [SPACE])

    def test_nothing_is_saved_with_memory_off(self):
        self.quiet(agent.solve, "agent-b-off", "Agent B", "Cursor", agent.NoMemory())
        self.assertEqual(self.fake.spaces, {})


if __name__ == "__main__":
    unittest.main()
