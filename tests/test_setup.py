"""teammem init / doctor and the Claude Code hooks, offline: a temp project and the fake Geniffy client.

    python -m unittest discover -s tests -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from teammem import hooks, install, memory  # noqa: E402
from tests.fake_geniffy import FakeGeniffy  # noqa: E402

FAKE_KEY = "gnf_live_" + "FAKEFAKEFAKE1234"


def read(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8") as f:
        return f.read()


class Init(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.environ["GENIFFY_API_KEY"] = FAKE_KEY  # init must never copy it anywhere

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        os.environ.pop("GENIFFY_API_KEY", None)

    def test_writes_every_link_and_no_key(self):
        changed = install.init(self.root)
        for rel in (".mcp.json", ".cursor/mcp.json", ".codex/config.toml", "opencode.json", "AGENTS.md",
                    "CLAUDE.md", ".gitignore", ".env.example", ".env", ".claude/settings.local.json"):
            self.assertIn(rel, changed)
            self.assertNotIn("gnf_live_", read(self.root, rel), rel)
        self.assertEqual(json.loads(read(self.root, ".mcp.json"))["mcpServers"]["geniffy"]["headers"]["Authorization"],
                         "Bearer ${GENIFFY_API_KEY}")
        self.assertEqual(json.loads(read(self.root, "opencode.json"))["mcp"]["geniffy"]["headers"]["Authorization"],
                         "Bearer {env:GENIFFY_API_KEY}")
        self.assertIn("@AGENTS.md", read(self.root, "CLAUDE.md"))
        self.assertIn(".claude/settings.local.json", read(self.root, ".gitignore"))
        self.assertEqual(os.stat(os.path.join(self.root, ".env")).st_mode & 0o777, 0o600)
        hooks_cfg = json.loads(read(self.root, ".claude/settings.local.json"))["hooks"]
        self.assertEqual(set(hooks_cfg), {"SessionStart", "UserPromptSubmit", "SessionEnd"})
        self.assertTrue(install._our_hook(hooks_cfg["SessionEnd"][0]["hooks"][0]["command"], "session-end"))

    def test_keeps_what_was_there_and_running_twice_changes_nothing(self):
        os.makedirs(os.path.join(self.root, ".claude"))
        with open(os.path.join(self.root, ".mcp.json"), "w") as f:
            json.dump({"mcpServers": {"other": {"command": "x"}}}, f)
        with open(os.path.join(self.root, ".claude", "settings.local.json"), "w") as f:
            json.dump({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo mine"}]}]}}, f)
        with open(os.path.join(self.root, "AGENTS.md"), "w") as f:
            f.write("# Our rules\nUse tabs.\n")
        install.init(self.root)
        self.assertEqual(install.init(self.root), [])
        self.assertIn("other", json.loads(read(self.root, ".mcp.json"))["mcpServers"])
        start = json.loads(read(self.root, ".claude/settings.local.json"))["hooks"]["SessionStart"]
        self.assertEqual([h["hooks"][0]["command"].split()[-1] for h in start], ["mine", "session-start"])
        agents = read(self.root, "AGENTS.md")
        self.assertTrue(agents.startswith("# Our rules\nUse tabs.\n"))
        self.assertEqual(agents.count(install.BEGIN), 1)

    def test_bad_json_stops_init_before_anything_is_written(self):
        with open(os.path.join(self.root, "opencode.json"), "w") as f:
            f.write("{ not json")
        with self.assertRaises(install.InitError):
            install.init(self.root)
        self.assertFalse(os.path.exists(os.path.join(self.root, ".mcp.json")))

    def test_doctor_flags_a_key_written_in_a_config(self):
        install.init(self.root)
        with open(os.path.join(self.root, ".cursor/mcp.json"), "w") as f:
            json.dump({"mcpServers": {"geniffy": {"url": install.MCP_URL,
                                                  "headers": {"Authorization": f"Bearer {FAKE_KEY}"}}}}, f)
        checks = dict((msg.split(":")[0].split(" ")[0], status) for status, msg in install.check_configs(self.root))
        self.assertEqual(checks[".cursor/mcp.json"], install.FAIL)
        self.assertEqual(checks[".mcp.json"], install.OK)
        files = install.check_files(self.root)
        self.assertTrue(all(s == install.OK for s, m in files if not m.startswith(".env")), files)

    def test_repo_agents_md_is_the_shipped_protocol(self):
        self.assertIn(install.BEGIN + "\n" + install.protocol() + install.END, read(ROOT, "AGENTS.md"))


class Hooks(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.state = tempfile.mkdtemp()
        self.cwd = os.getcwd()
        self.fake = FakeGeniffy()
        memory._client = self.fake
        os.environ.update({"GENIFFY_SPACE": "team_hooks_test", "GENIFFY_API_KEY": FAKE_KEY,
                           "TEAMMEM_STATE_DIR": self.state, "TEAMMEM_KEY_EXPORTED": "1", "TEAMMEM_PROJECT": "ledger"})
        self.space = self.fake.space("team_hooks_test")

    def tearDown(self):
        os.chdir(self.cwd)
        memory._client = None
        for k in ("GENIFFY_API_KEY", "TEAMMEM_STATE_DIR", "TEAMMEM_KEY_EXPORTED", "TEAMMEM_PROJECT"):
            os.environ.pop(k, None)
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self.state, ignore_errors=True)

    def transcript(self, records):
        path = os.path.join(self.root, "t.jsonl")
        with open(path, "w") as f:
            for r in records:
                f.write(json.dumps(r) + "\n")
        return path

    def test_session_start_puts_the_briefing_in_context(self):
        memory.remember(None, "DEAD END - do not retry for bug 'paise-rounding': fix 'round-float'")
        text = hooks.session_start({"cwd": self.root})
        self.assertIn("Team memory from Geniffy (space team_hooks_test)", text)
        self.assertIn("DEAD END", text)
        self.assertNotIn("not exported", text)

    def test_session_start_warns_when_mcp_cannot_see_the_key(self):
        os.environ["TEAMMEM_KEY_EXPORTED"] = "0"
        self.assertIn("geniffy MCP tools will fail with 401", hooks.session_start({"cwd": self.root}))
        os.environ.pop("GENIFFY_API_KEY")
        self.assertEqual(hooks.session_start({"cwd": self.root}), hooks.NO_KEY)

    def test_first_prompt_gets_matching_notes_once(self):
        memory.remember(None, "WORKING FIX for bug 'paise-rounding': fix 'decimal-str-half-up'")
        data = {"cwd": self.root, "session_id": f"s-{os.getpid()}-{id(self)}", "prompt": "ledger off by a paisa"}
        self.assertIn("WORKING FIX", hooks.first_prompt(data))
        self.assertIsNone(hooks.first_prompt(data))

    def test_session_end_saves_the_session_without_secrets_and_writes_a_missing_handoff(self):
        path = self.transcript([
            {"type": "user", "message": {"role": "user", "content": "fix to_paise"}},
            {"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "thinking", "thinking": "private"},
                {"type": "tool_use", "name": "Edit", "input": {"file_path": os.path.join(self.root, "money.py")}}]}},
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "content": f"ok GENIFFY_API_KEY={FAKE_KEY} AWS AKIAABCDEFGHIJKLMNOP"}]}},
            {"type": "assistant", "isSidechain": True, "message": {"role": "assistant", "content": "subagent"}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Tests pass."}]}},
        ])
        out = hooks.session_end({"cwd": self.root, "session_id": "s1", "transcript_path": path})
        self.assertEqual(out, {"saved": 4, "handoff": True})
        run_id, messages = self.space.runs[0]
        blob = json.dumps(messages)
        self.assertEqual(run_id, "s1")
        for leaked in ("gnf_live_", "AKIA", "private", "subagent"):
            self.assertNotIn(leaked, blob)
        handoff = [r for r in self.space.rows if r["external_id"] == "handoff:ledger"][0]["text"]
        self.assertIn("Edited money.py", handoff)
        self.assertIn("Tests pass.", handoff)
        # Saved once: ending again (e.g. after a resume) sends nothing new.
        self.assertEqual(hooks.session_end({"cwd": self.root, "session_id": "s1", "transcript_path": path})["saved"], 0)

    def test_no_automatic_handoff_when_the_agent_wrote_one(self):
        path = self.transcript([
            {"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "name": "Write", "input": {"file_path": "a.py"}},
                {"type": "tool_use", "name": "mcp__geniffy__remember",
                 "input": {"key": "handoff:ledger", "text": "HANDOFF for project ledger ..."}}]}}])
        self.assertFalse(hooks.session_end({"cwd": self.root, "session_id": "s2", "transcript_path": path})["handoff"])
        path = self.transcript([  # the shell fallback, as a real agent called it
            {"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "name": "Edit", "input": {"file_path": "a.py"}},
                {"type": "tool_use", "name": "Bash",
                 "input": {"command": 'TM=/x/teammem; "$TM" handoff --done "fixed" --next "-" --broken "none"'}}]}}])
        self.assertFalse(hooks.session_end({"cwd": self.root, "session_id": "s3", "transcript_path": path})["handoff"])

    def test_first_prompt_puts_recorded_fix_attempts_first(self):
        memory.remember(None, "The shop ships on Tuesdays.")
        memory.record_attempt(None, bug="paise-rounding", fix="round-float", result="failed", what="round(amount*100)",
                              why="100 != 101", agent="A", project="ledger")
        text = hooks.first_prompt({"cwd": self.root, "session_id": f"t-{id(self)}", "prompt": "off by a paisa"})
        attempts = text.index(hooks.ATTEMPTS)
        self.assertLess(attempts, text.index("DEAD END - do not retry for bug 'paise-rounding'"))
        self.assertNotIn("[attempt bug=", text)

    def test_briefing_drops_the_unread_session_tail(self):
        briefing = ("Said last, not yet read into what follows:\n- The assistant: \"[tool Bash] {...}\"\n"
                    "- The user: \"[tool result] ok\"\nWhere things stand (shop):\n- Focus: the paise bug\n"
                    "Lessons learned here:\n- Deep-copy defaults.")
        self.assertEqual(hooks.drop_unread_tail(briefing),
                         "Where things stand (shop):\n- Focus: the paise bug\nLessons learned here:\n- Deep-copy defaults.")

    def test_redact(self):
        text = hooks.redact(f"token {FAKE_KEY}, password: hunter2hunter2, sk-ant-api03-abcdefghijkl, x=1, "
                            f"{os.path.expanduser('~')}/code/shop")
        self.assertIn("~/code/shop", text)
        self.assertNotIn("gnf_live_", text)
        self.assertNotIn("hunter2", text)
        self.assertNotIn("sk-ant-api03", text)
        self.assertIn("x=1", text)


if __name__ == "__main__":
    unittest.main()
