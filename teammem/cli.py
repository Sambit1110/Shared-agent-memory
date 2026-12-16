"""teammem CLI: the shell fallback for agents without MCP, and the admin tools for the team.

    python -m teammem brief "ledger off by a paisa"        # briefing() at session start
    python -m teammem search "to_paise AssertionError 100 != 101"  # what was tried before
    python -m teammem dead-end --bug paise-rounding --fix round-float --what "..." --why "..."
    python -m teammem worked   --bug paise-rounding --fix decimal-str-half-up --what "..." --why "..."
    python -m teammem handoff --done "..." --next "..." --broken "..."
    python -m teammem remember "Decision: amounts are Decimal, never float"
    python -m teammem context "What do we know about the INR parser?"   # What do you remember?
    python -m teammem list
    python -m teammem correct 42 "decimal-str-half-up fails on gateway v2 strings like '1,005.50'"
    python -m teammem keys create --name Priya --expires 2027-01-31     # whole-account key needed
    python -m teammem keys list
    python -m teammem forget --yes                                      # erase the team space
    python -m teammem init                    # connect this project's agents: MCP configs, AGENTS.md, Claude Code hooks
    python -m teammem doctor                  # check every link: key, space, MCP, configs, hooks
    python -m teammem hook session-start      # run by Claude Code itself (installed by init)
"""
from __future__ import annotations

import argparse
import logging
import os
import sys

from . import memory


def _agent() -> str:
    return os.environ.get("TEAMMEM_AGENT", "agent")


def _project(given=None) -> str:
    """The same project name the hooks use: --project, else TEAMMEM_PROJECT, else this folder's name."""
    return given or os.environ.get("TEAMMEM_PROJECT") or os.path.basename(os.getcwd())


def main(argv=None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    exported = bool(os.environ.get("GENIFFY_API_KEY"))  # before .env: what an agent started from this shell sees
    os.environ.setdefault("TEAMMEM_KEY_EXPORTED", "1" if exported else "0")  # for the hooks
    memory.load_dotenv()
    p = argparse.ArgumentParser(prog="teammem", description="Shared Geniffy memory for coding agents")
    p.add_argument("--space", default=None, help=f"team space (default: $GENIFFY_SPACE or {memory.DEFAULT_SPACE})")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("brief", help="briefing for a task (start of every session)")
    s.add_argument("task")
    s.add_argument("--project")

    s = sub.add_parser("search", help="search what was tried before")
    s.add_argument("query")

    for name in ("dead-end", "worked", "stopped-working"):
        s = sub.add_parser(name, help=f"record a fix attempt ({name})")
        s.add_argument("--bug", required=True)
        s.add_argument("--fix", required=True, help="short slug for the fix, e.g. round-float")
        s.add_argument("--what", required=True, help="what the fix does")
        s.add_argument("--why", required=True, help="the error or proof")
        s.add_argument("--project", help="default: $TEAMMEM_PROJECT or this folder's name")

    s = sub.add_parser("handoff", help="end-of-session handoff: done, next, broken")
    s.add_argument("--done", required=True)
    s.add_argument("--next", required=True)
    s.add_argument("--broken", required=True)
    s.add_argument("--project", help="default: $TEAMMEM_PROJECT or this folder's name")

    s = sub.add_parser("remember", help="save a short decision or note")
    s.add_argument("text")
    s.add_argument("--title")

    s = sub.add_parser("context", help="What do you remember? (context())")
    s.add_argument("question")

    sub.add_parser("list", help="list learned memories with their ids")

    s = sub.add_parser("correct", help="correct a memory that is wrong (e.g. a fix stopped working)")
    s.add_argument("memory_id", type=int)
    s.add_argument("text")

    s = sub.add_parser("keys", help="teammate keys limited to the team space")
    ks = s.add_subparsers(dest="keys_cmd", required=True)
    k = ks.add_parser("create")
    k.add_argument("--name", required=True)
    k.add_argument("--expires", default="2027-01-31")
    ks.add_parser("list")

    s = sub.add_parser("forget", help="erase the whole team space (cannot be undone)")
    s.add_argument("--yes", action="store_true", help="required: confirms the erase")

    s = sub.add_parser("init", help="connect this project's agents to the team space (safe to run again)")
    s.add_argument("--dir", default=".", help="project folder (default: here)")
    s.add_argument("--tools", default="claude,cursor,codex,opencode", help="MCP configs to write")
    s.add_argument("--no-hooks", action="store_true", help="skip the Claude Code hooks")

    s = sub.add_parser("doctor", help="check the key, the space, the MCP connection, configs and hooks")
    s.add_argument("--dir", default=".", help="project folder (default: here)")

    s = sub.add_parser("hook", help="run by Claude Code hooks; reads the hook's JSON on stdin")
    s.add_argument("event", choices=["session-start", "prompt", "session-end"])

    a = p.parse_args(argv)
    team = a.space

    if a.cmd == "hook":
        from . import hooks
        return hooks.run(a.event)
    if a.cmd in ("init", "doctor"):
        return _setup(a, exported)

    if a.cmd == "brief":
        print(memory.recall(team, a.task, project=a.project))
    elif a.cmd == "search":
        res = memory.space_for(team).search_full(a.query, limit=10)
        for m in res["memories"]:
            print(f"memory:{m.id}  {m.text}")
        for item in res["saved"]:
            print(f"saved  [{item.get('status')}] {str(item.get('text', ''))[:300]}")
        for item in res["lessons"]:
            print(f"lesson {item}")
        if not any(res[k] for k in ("memories", "saved", "lessons")):
            print("Nothing found. Nobody has tried this yet.")
    elif a.cmd in ("dead-end", "worked", "stopped-working"):
        result = {"dead-end": "failed", "worked": "worked", "stopped-working": "stopped_working"}[a.cmd]
        src = memory.record_attempt(team, bug=a.bug, fix=a.fix, result=result, what=a.what, why=a.why,
                                    agent=_agent(), project=_project(a.project))
        print(f"saved {result}: {a.bug}/{a.fix} (source {src.id})")
    elif a.cmd == "handoff":
        src = memory.handoff(team, agent=_agent(), done=a.done, next=a.next, broken=a.broken, project=_project(a.project))
        print(f"handoff saved (source {src.id})")
    elif a.cmd == "remember":
        src = memory.remember(team, a.text, title=a.title)
        print(f"saved (source {src.id})")
    elif a.cmd == "context":
        print(memory.context(team, a.question))
    elif a.cmd == "list":
        for m in memory.list_memories(team):
            print(f"memory:{m.id}  [{m.kind}] {m.text}")
    elif a.cmd == "correct":
        memory.correct(team, a.memory_id, a.text)
        print(f"memory:{a.memory_id} corrected; the old one stays in its history")
    elif a.cmd == "keys":
        if a.keys_cmd == "create":
            key = memory.make_key(team, a.name, a.expires)
            print(f"Key for {key.name}, limited to space {key.space}, expires {key.expires_at}.")
            print("Shown once. Send it to them privately; they put it in their own .env as GENIFFY_API_KEY:")
            print(key.key)
        else:
            for key in memory.list_keys(team):
                print(f"{key.id}  {key.name:<16} {key.starts_with}...  expires {key.expires_at}  last used {key.last_used_at}")
    elif a.cmd == "forget":
        if not a.yes:
            print(f"This erases everything in space '{team or memory.team_space()}' and cannot be undone. "
                  "Run again with --yes.")
            return 1
        memory.forget(team)
        print("Team space erased.")
    return 0


def _setup(a, exported: bool) -> int:
    from . import install

    if a.space:
        os.environ["GENIFFY_SPACE"] = a.space
    if a.cmd == "init":
        try:
            changed = install.init(a.dir, tools=[t.strip() for t in a.tools.split(",") if t.strip()],
                                   hooks=not a.no_hooks)
        except install.InitError as e:
            print(f"init stopped: {e}")
            return 1
        print("Changed: " + (", ".join(changed) if changed else "nothing (already set up)"))
        print(f"Agents found on this machine: {', '.join(install.installed_tools()) or 'none'}")
        print("Next: put your teammate key in .env as GENIFFY_API_KEY (never commit it), then run `teammem doctor`.")
        return 0
    memory.load_dotenv(os.path.join(a.dir, ".env"))
    marks = {install.OK: "  ok  ", install.WARN: " warn ", install.FAIL: " FAIL "}
    checks = install.doctor(a.dir, exported)
    for status, message in checks:
        print(f"[{marks[status]}] {message}")
    failed = sum(1 for s, _ in checks if s == install.FAIL)
    print(f"\n{failed} problem(s) to fix." if failed else "\nAll set: agents here share the team space.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
