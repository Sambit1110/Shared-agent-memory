"""PS-05 demo: save, return, retrieve, continue, with a counter of what memory saved.

    python demo/run_demo.py a                    # Agent A (Claude Code) hits the bug: 2 dead ends, then the fix
    python demo/run_demo.py b --memory off       # Agent B (Cursor) with memory OFF: the baseline
    python demo/run_demo.py b                    # Agent B (Cursor) with memory ON: skips both dead ends
    python demo/run_demo.py counter              # what memory saved
    python demo/run_demo.py all                  # a, b off, b on, counter
    python demo/run_demo.py regress              # a week later the fix stops working: correct()
    python demo/run_demo.py reset --yes          # erase the demo space (whole-account key)

Uses GENIFFY_SPACE (default team_ps05). For a clean recording use a throwaway space, e.g.
GENIFFY_SPACE=team_ps05_demo.
"""
from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agent import GeniffyMemory, NoMemory, load, solve  # noqa: E402
from teammem import memory  # noqa: E402


def banner(text: str) -> None:
    print("\n" + "═" * 78 + f"\n  {text}\n" + "═" * 78, flush=True)


def scene_a(tool: str) -> None:
    banner(f"SAVE · Agent A in {tool} hits the bug (memory ON, space {memory.team_space()})")
    solve("agent-a", "Agent A", tool, GeniffyMemory(f"Agent A ({tool})"))


def scene_b(tool: str, mem_on: bool) -> None:
    if mem_on:
        banner(f"RETURN · RETRIEVE · CONTINUE · a fresh Agent B in {tool}, memory ON")
        solve("agent-b-on", "Agent B", tool, GeniffyMemory(f"Agent B ({tool})"))
    else:
        banner(f"BASELINE · the same fresh Agent B in {tool}, memory OFF")
        solve("agent-b-off", "Agent B", tool, NoMemory())


def counter() -> int:
    off, on = load("agent-b-off"), load("agent-b-on")
    if not off or not on:
        print("Run `b --memory off` and `b` first.")
        return 1
    banner("WHAT MEMORY SAVED · same bug, same agent, memory OFF vs ON")
    rows = [("fix attempts", "fix_attempts"), ("test runs", "test_runs")]
    print(f"  {'':<22}{'memory OFF':>22}{'memory ON':>22}{'saved':>8}")
    for name, key in rows:
        a, b = off[key], on[key]
        print(f"  {name:<22}{a:>22}{b:>22}{a - b:>8}")
    print(f"  {'dead ends skipped':<22}{'-':>22}{len(on['skipped']):>22}   {', '.join(on['skipped'])}")
    print(f"  {'fixed by':<22}{str(off['fixed_by']):>22}{str(on['fixed_by']):>22}")
    saved = off["fix_attempts"] - on["fix_attempts"]
    pct = round(100 * saved / off["fix_attempts"]) if off["fix_attempts"] else 0
    print(f"\n  ► Memory saved {saved} of {off['fix_attempts']} fix attempts ({pct}%): "
          f"Agent B skipped {len(on['skipped'])} known dead ends and applied the working fix first.\n")
    return 0


def scene_regress(tool: str) -> None:
    banner(f"CORRECT · a week later, Agent C in {tool}: gateway v2 sends amounts as strings and the remembered fix fails")
    extra = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "regression", "test_money_v2.py")]
    solve("agent-c-regress", "Agent C", tool, GeniffyMemory(f"Agent C ({tool})"), extra_tests=extra)


def main(argv=None) -> int:
    memory.load_dotenv(os.path.join(ROOT, ".env"))
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="scene", required=True)
    s = sub.add_parser("a")
    s.add_argument("--tool", default="Claude Code")
    s = sub.add_parser("b")
    s.add_argument("--tool", default="Cursor")
    s.add_argument("--memory", choices=["on", "off"], default="on")
    sub.add_parser("counter")
    s = sub.add_parser("all")
    s.add_argument("--tool-a", default="Claude Code")
    s.add_argument("--tool-b", default="Cursor")
    s = sub.add_parser("regress")
    s.add_argument("--tool", default="Codex")
    s = sub.add_parser("reset")
    s.add_argument("--yes", action="store_true")
    a = p.parse_args(argv)

    if a.scene == "a":
        scene_a(a.tool)
    elif a.scene == "b":
        scene_b(a.tool, a.memory == "on")
    elif a.scene == "counter":
        return counter()
    elif a.scene == "all":
        scene_a(a.tool_a)
        scene_b(a.tool_b, False)
        scene_b(a.tool_b, True)
        return counter()
    elif a.scene == "regress":
        scene_regress(a.tool)
    elif a.scene == "reset":
        if not a.yes:
            print(f"This erases space '{memory.team_space()}' and cannot be undone. Add --yes.")
            return 1
        memory.forget(None)
        print(f"Erased space '{memory.team_space()}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
