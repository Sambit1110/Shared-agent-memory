"""Live check against Geniffy: write a note, wait until it is learned, find it in the briefing, erase the space.

Skipped without GENIFFY_API_KEY. Uses a throwaway space and erases it at the end, which needs your
whole-account key (a teammate key is limited to the team space and cannot erase it).

    GENIFFY_API_KEY=gnf_live_... python -m unittest tests.test_live -v
"""
import os
import sys
import unittest
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from teammem import memory  # noqa: E402

memory.load_dotenv()


@unittest.skipUnless(os.environ.get("GENIFFY_API_KEY"), "needs GENIFFY_API_KEY")
class LiveRoundTrip(unittest.TestCase):
    def test_save_wait_brief_forget(self):
        space = f"team_ps05_test_{uuid.uuid4().hex[:8]}"
        try:
            src = memory.record_attempt(space, bug="live-check", fix="flip-the-flux-capacitor", result="failed",
                                        what="test fix", why="ZeroDivisionError in live test", agent="test",
                                        wait=True)
            self.assertTrue(src.done, f"source not learned: {src.status} {src.error}")
            found = memory.known_attempts(space, bug="live-check", error="ZeroDivisionError",
                                          candidates=["flip-the-flux-capacitor"])
            self.assertEqual(found["flip-the-flux-capacitor"]["result"], "failed")
            brief = memory.recall(space, "live-check ZeroDivisionError flux capacitor")
            self.assertIn("flux", brief.lower())
        finally:
            memory.forget(space)


if __name__ == "__main__":
    unittest.main()
