"""A scripted coding agent for the reproducible demo.

It does what the AGENTS.md protocol asks of a real agent: briefing first, reproduce the bug,
search memory before any fix, skip dead ends, try a known working fix first, record every
outcome, and leave a handoff. Every test run is real (python -m unittest in a fresh copy of
demo/ledger_app); only the choice of which fix to try is scripted, so the counter is reproducible.
The order follows what real agents did on this bug: a real Claude Code session tried round() first
and saved it as a dead end (see README, "What real agents did").

Memory is swapped in through two small classes: GeniffyMemory (calls teammem.memory) and
NoMemory (memory off), so the same agent runs with memory on and off.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, ".runs")

BUG = "paise-rounding"
PROJECT = "demo"
TASK = ("Bug paise-rounding: the split-bill ledger is off by a paisa on some gateway payments. "
        "to_paise() in demo/ledger_app/money.py gets floats in rupees; make test_money pass.")


@dataclass
class Fix:
    slug: str
    file: str
    what: str


# The order a fresh agent tends to try them in: the smallest change first.
# Each file holds new definitions appended to money.py (a later def replaces the earlier one).
CANDIDATES: List[Fix] = [
    Fix("round-float", "round_float.py", "round(amount * 100) instead of int(amount * 100)"),
    Fix("decimal-from-float", "decimal_from_float.py",
        "reuse as_decimal(amount) and quantize ROUND_HALF_UP; as_decimal does Decimal(float)"),
    Fix("decimal-str-half-up", "decimal_str_half_up.py",
        "as_decimal reads floats via Decimal(str(amount)), then quantize ROUND_HALF_UP"),
]


# ── memory on / off ──────────────────────────────────────────────────────────────────────────


class NoMemory:
    on = False

    def briefing(self, cue: str) -> Optional[str]:
        return None

    def known(self, error: str) -> Dict[str, Dict[str, Any]]:
        return {}

    def skills(self, error: str) -> List[Dict[str, Any]]:
        return []

    def record(self, fix: Fix, result: str, why: str) -> None:
        pass

    def handoff(self, done: str, next: str, broken: str) -> None:
        pass

    def save_run(self, run_id: str, messages: List[Dict[str, Any]]) -> None:
        pass

    def correct_working_fix(self, fix: Fix, text: str) -> Optional[int]:
        return None


class GeniffyMemory(NoMemory):
    on = True

    def __init__(self, agent: str, team: Optional[str] = None):
        from teammem import memory

        self.m, self.team, self.agent = memory, team, agent
        self._last_source = None

    def briefing(self, cue: str) -> str:
        return self.m.recall(self.team, cue)

    def known(self, error: str) -> Dict[str, Dict[str, Any]]:
        return self.m.known_attempts(self.team, bug=BUG, error=error, candidates=[f.slug for f in CANDIDATES])

    def skills(self, error: str) -> List[Dict[str, Any]]:
        try:
            return self.m.match_skills(self.team, error, command="python -m unittest test_money", project=PROJECT)
        except Exception:  # skills are a bonus; never block the fix on them
            return []

    def record(self, fix: Fix, result: str, why: str) -> None:
        self._last_source = self.m.record_attempt(self.team, bug=BUG, fix=fix.slug, result=result, what=fix.what,
                                                  why=why, agent=self.agent, project=PROJECT)

    def handoff(self, done: str, next: str, broken: str) -> None:
        # wait=True: the next agent's briefing will already contain it.
        self.m.handoff(self.team, agent=self.agent, done=done, next=next, broken=broken, project=PROJECT, wait=True)

    def save_run(self, run_id: str, messages: List[Dict[str, Any]]) -> None:
        self.m.save_run(self.team, run_id, messages, title=f"{self.agent}: {BUG}", project=PROJECT)

    def correct_working_fix(self, fix: Fix, text: str) -> Optional[int]:
        found = self.m.find_memory_about(self.team, f"working fix {BUG} {fix.slug}", fix.slug,
                                         prefer=("working fix", "works", "completed using", "fixed with"))
        if found is None:
            return None
        self.m.correct(self.team, found.id, text)
        return found.id


# ── the agent ────────────────────────────────────────────────────────────────────────────────


@dataclass
class Run:
    label: str
    agent: str
    tool: str
    memory: bool
    test_runs: int = 0
    fix_attempts: int = 0
    skipped: List[str] = field(default_factory=list)
    tried: List[str] = field(default_factory=list)
    fixed_by: Optional[str] = None
    seconds: float = 0.0
    briefing: Optional[str] = None


def say(who: str, text: str) -> None:
    print(f"  [{who}] {text}", flush=True)


def run_tests(workdir: str, extra_tests: Optional[List[str]] = None) -> (bool, str):
    for t in extra_tests or []:
        shutil.copy(t, workdir)
    p = subprocess.run([sys.executable, "-m", "unittest", "-q"], cwd=workdir, capture_output=True, text=True,
                       timeout=60)
    return p.returncode == 0, (p.stdout + p.stderr)


def error_summary(output: str) -> str:
    """The lines an agent would paste into a search: the exception lines and the FAILED count."""
    lines = [l.strip()[:140] for l in output.splitlines()
             if ("Error" in l and ":" in l) or l.startswith("FAILED") or "InvalidOperation" in l]
    seen, out = set(), []
    for l in lines:
        if l not in seen:
            seen.add(l)
            out.append(l)
    return " | ".join(out)[:600] or output.strip().splitlines()[-1]


def solve(label: str, agent: str, tool: str, mem: NoMemory, extra_tests: Optional[List[str]] = None,
          trust_working: bool = True) -> Run:
    run = Run(label=label, agent=agent, tool=tool, memory=mem.on)
    who = f"{agent} · {tool} · memory {'ON' if mem.on else 'OFF'}"
    started = time.monotonic()
    transcript: List[Dict[str, Any]] = [{"role": "user", "content": TASK}]
    work = tempfile.mkdtemp(prefix="ledger_")
    shutil.copytree(os.path.join(HERE, "ledger_app"), work, dirs_exist_ok=True)
    with open(os.path.join(work, "money.py"), encoding="utf-8") as f:
        original = f.read()

    if mem.on:
        run.briefing = mem.briefing(TASK)
        say(who, "briefing() with the task:")
        for line in run.briefing.splitlines()[:30]:   # one row per line, so the video shows the whole shape
            print(f"      │ {line[:150]}{'…' if len(line) > 150 else ''}")

    ok, out = run_tests(work, extra_tests)
    run.test_runs += 1
    error = error_summary(out)
    say(who, f"reproduced the bug: {error[:160]}")
    transcript.append({"role": "assistant", "content": f"$ python -m unittest test_money\n{out[-1500:]}"})

    order = list(CANDIDATES)
    remembered_working: List[Fix] = []
    if mem.on:
        known = mem.known(error)
        say(who, f"searched memory for the error: {len(known)} earlier attempt(s) found")
        for slug, k in known.items():
            say(who, f"  - {slug}: {k['result']} (found by {k['found_by']})")
        for s in mem.skills(error):
            say(who, f"  approved skill card: {str(s.get('card', ''))[:200]}")
        working = [f for f in order if known.get(f.slug, {}).get("result") == "worked" and trust_working]
        remembered_working = list(working)
        failed = {s for s, k in known.items() if k["result"] == "failed"}
        stale = {s for s, k in known.items() if k["result"] == "stopped_working"}
        run.skipped = [f.slug for f in order if f.slug in failed]
        for s in run.skipped:
            say(who, f"SKIP {s}: known dead end")
        order = working + [f for f in order if f not in working and f.slug not in failed and f.slug not in stale] \
            + [f for f in order if f.slug in stale]

    for fix in order:
        run.fix_attempts += 1
        run.tried.append(fix.slug)
        with open(os.path.join(HERE, "fixes", fix.file), encoding="utf-8") as f:
            patch = f.read()
        with open(os.path.join(work, "money.py"), "w", encoding="utf-8") as f:
            f.write(original + "\n\n" + patch)
        ok, out = run_tests(work, extra_tests)
        run.test_runs += 1
        transcript.append({"role": "assistant",
                           "content": f"Tried fix {fix.slug} ({fix.what}).\n$ python -m unittest test_money\n{out[-1500:]}"})
        if ok:
            run.fixed_by = fix.slug
            say(who, f"TRY {fix.slug}: tests pass ✔")
            mem.record(fix, "worked", "python -m unittest passes (all 8 ledger cases).")
            break
        why = error_summary(out)
        if fix in remembered_working:
            say(who, f"TRY {fix.slug}: the remembered WORKING FIX fails now ✘  {why[:120]}")
            mem.record(fix, "stopped_working", why)
            fixed_id = mem.correct_working_fix(
                fix, f"Fix '{fix.slug}' for bug '{BUG}' no longer works: it fails on new cases ({why[:300]}). "
                     f"Do not apply it as-is.")
            say(who, f"correct() on memory:{fixed_id}: marked the old 'works' memory wrong" if fixed_id
                else "correct(): the learned 'works' memory was not found yet; the stopped_working note stands")
            continue
        say(who, f"TRY {fix.slug}: still failing ✘  {why[:120]}")
        mem.record(fix, "failed", why)

    run.seconds = round(time.monotonic() - started, 2)
    dead = [s for s in run.tried if s != run.fixed_by]
    mem.handoff(
        done=f"{BUG} fixed with {run.fixed_by}." if run.fixed_by else f"{BUG} not fixed.",
        next=("Check gateway v2's amount format before it ships (strings, not floats?)." if run.fixed_by
              else f"Find a fix for {BUG} that also passes the new cases; do not re-apply {', '.join(run.tried)} as-is."),
        broken=(f"Dead ends tried this session: {', '.join(dead)}." if dead else "Nothing known broken.")
        + ("" if run.fixed_by else " The bug is still open."),
    )
    if mem.on:
        say(who, "handoff saved (done / next / broken)")
        mem.save_run(f"{label}-{uuid.uuid4().hex[:8]}", transcript)
    shutil.rmtree(work, ignore_errors=True)
    save(run)
    return run


def save(run: Run) -> None:
    os.makedirs(RUNS, exist_ok=True)
    with open(os.path.join(RUNS, f"{run.label}.json"), "w", encoding="utf-8") as f:
        json.dump(asdict(run), f, indent=2, ensure_ascii=False)


def load(label: str) -> Optional[Dict[str, Any]]:
    path = os.path.join(RUNS, f"{label}.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)
