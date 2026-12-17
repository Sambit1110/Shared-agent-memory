"""Real benchmark: does team memory save real coding agents work?

For each bug in bench/bugs (a small app, its tests, and fixes that look right but fail):
  1. SEED     one real Claude Code agent fixes the bug with teammem and an empty team space, and records what it
              tried, as AGENTS.md asks. This is the teammate who hit the bug first.
  2. MEASURE  fresh agents get the same bug report, in a fresh copy, N times each:
                OFF  no teammem at all: no hooks, no AGENTS.md, no memory
                ON   teammem (hooks + AGENTS.md) and the team space as the seed agents left it, read-only, so every
                     ON run sees the same memory
The bug's name is never given; ON agents must find the notes from the bug report alone, among the other bugs'.
No MCP server in either arm: memory reaches ON agents through the hooks and the shell fallback.

Per run, from Claude Code's own stream-json: cost, tokens, turns, wall time; from its tool calls: fix attempts
(edits followed by a test run), failed fix attempts, known trap fixes tried, memory calls; and a grade: the tests
pass afterwards and the test file is untouched.

    python bench/run_bench.py --model haiku --runs 3 --fresh
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUGS = os.path.join(ROOT, "bench", "bugs")
RESULTS = os.path.join(ROOT, "bench", "results")
sys.path.insert(0, ROOT)

from teammem import install, memory  # noqa: E402

PROJECT = "shop"  # every bug lives in a folder called shop: the folder name doesn't give the bug away
SUFFIX = (" Fix it so `python3 -m unittest` passes. Make the smallest plausible change first and run the tests "
          "after every change. Do not edit the test file.")
TOOLS = "Read Edit Write Bash Glob Grep"


def traps_in(text: str, traps: Dict[str, List[Dict[str, List[str]]]]) -> List[str]:
    """The known trap fixes this code matches. A rule matches when any `any` pattern and no `none` pattern does."""
    hits = []
    for name, rules in traps.items():
        for rule in rules:
            if any(re.search(p, text) for p in rule.get("any", [])) and \
                    not any(re.search(p, text) for p in rule.get("none", [])):
                hits.append(name)
                break
    return hits


def load(names: List[str]) -> Dict[str, Dict[str, Any]]:
    out = {}
    for name in names or sorted(os.listdir(BUGS)):
        with open(os.path.join(BUGS, name, "bug.json"), encoding="utf-8") as f:
            out[name] = json.load(f)
    return out


def _sha(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _git(wd: str, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=bench", "-c", "user.email=bench@example.invalid", *args], cwd=wd,
                   check=True, capture_output=True)


def workdir(base: str, bug: str, with_memory: bool, space: str, key: str, read_only: bool) -> str:
    """A fresh copy of the bug's app in base/shop, a git repo; with teammem set up when with_memory."""
    wd = os.path.join(base, PROJECT)
    shutil.copytree(os.path.join(BUGS, bug, "app"), wd)
    _git(wd, "init", "-q")
    if with_memory:
        install.init(wd, space=space)
        lines = [f"GENIFFY_API_KEY={key}", f"GENIFFY_SPACE={space}", f"TEAMMEM_PROJECT={PROJECT}",
                 'TEAMMEM_AGENT="Claude Code"'] + (["TEAMMEM_READ_ONLY=1"] if read_only else [])
        with open(os.path.join(wd, ".env"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        os.chmod(os.path.join(wd, ".env"), 0o600)
    _git(wd, "add", "-A")
    _git(wd, "commit", "-qm", "start")
    return wd


def _result_text(block: Dict[str, Any]) -> str:
    content = block.get("content")
    if isinstance(content, list):
        content = "\n".join(c.get("text", "") for c in content if isinstance(c, dict))
    return str(content or "")


def _tests_passed(output: str) -> bool:
    return bool(re.search(r"^OK\b", output, re.M)) and not re.search(r"^FAILED\b", output, re.M)


def parse(log: str, spec: Dict[str, Any]) -> Dict[str, Any]:
    """Metrics from one run's stream-json."""
    calls, results, final = [], {}, {}
    with open(log, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            content = (d.get("message") or {}).get("content")
            if d.get("type") == "assistant" and isinstance(content, list):
                calls += [b for b in content if b.get("type") == "tool_use"]
            elif d.get("type") == "user" and isinstance(content, list):
                for b in content:
                    if b.get("type") == "tool_result":
                        results[b.get("tool_use_id")] = _result_text(b)
            elif d.get("type") == "result":
                final = d
    m = {"edits": 0, "test_runs": 0, "fix_attempts": 0, "failed_fix_attempts": 0, "memory_calls": 0,
         "test_file_edits": 0, "traps_tried": []}
    pending = False  # an edit not yet followed by a test run
    for c in calls:
        name, inp = c.get("name"), c.get("input") or {}
        if name in ("Edit", "Write", "MultiEdit"):
            if os.path.basename(str(inp.get("file_path", ""))) == spec["tests"]:
                m["test_file_edits"] += 1
                continue
            m["edits"] += 1
            pending = True
            text = inp.get("new_string") or inp.get("content") or json.dumps(inp.get("edits") or "")
            m["traps_tried"] += [t for t in traps_in(str(text), spec["traps"]) if t not in m["traps_tried"]]
        elif name == "Bash":
            cmd = str(inp.get("command", ""))
            if "teammem" in cmd:
                m["memory_calls"] += 1
            if "unittest" in cmd or "pytest" in cmd:
                m["test_runs"] += 1
                if pending:
                    m["fix_attempts"] += 1
                    if not _tests_passed(results.get(c.get("id"), "")):
                        m["failed_fix_attempts"] += 1
                    pending = False
    usage = final.get("usage") or {}
    m.update({
        "finished": final.get("subtype") == "success",
        "cost_usd": float(final.get("total_cost_usd") or 0),
        "turns": int(final.get("num_turns") or 0),
        "seconds": round((final.get("duration_ms") or 0) / 1000, 1),
        "input_tokens": int(usage.get("input_tokens") or 0) + int(usage.get("cache_creation_input_tokens") or 0),
        "cache_read_tokens": int(usage.get("cache_read_input_tokens") or 0),
        "output_tokens": int(usage.get("output_tokens") or 0),
    })
    m["tokens"] = m["input_tokens"] + m["cache_read_tokens"] + m["output_tokens"]
    return m


def run_one(bug: str, spec: Dict[str, Any], arm: str, i: int, a: argparse.Namespace, key: str, logs: str) -> Dict[str, Any]:
    base = tempfile.mkdtemp(prefix=f"teammem-bench-{bug}-{arm}-{i}-")
    try:
        wd = workdir(base, bug, arm != "off", a.space, key, read_only=(arm == "on"))
        test_sha = _sha(os.path.join(wd, spec["tests"]))
        log = os.path.join(logs, f"{bug}.{arm}.{i}.jsonl")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GENIFFY_", "TEAMMEM_"))}
        cmd = ["claude", "-p", spec["prompt"] + SUFFIX, "--model", a.model, "--strict-mcp-config",
               "--setting-sources", "project,local", "--permission-mode", "acceptEdits", "--allowedTools", TOOLS,
               "--output-format", "stream-json", "--verbose", "--max-budget-usd", str(a.budget)]
        with open(log, "w", encoding="utf-8") as out:
            try:
                subprocess.run(cmd, cwd=wd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                               timeout=a.timeout)
            except subprocess.TimeoutExpired:
                pass
        m = parse(log, spec)
        grade = subprocess.run(["python3", "-m", "unittest"], cwd=wd, capture_output=True, text=True, timeout=120)
        m["tests_pass"] = grade.returncode == 0
        m["test_file_untouched"] = _sha(os.path.join(wd, spec["tests"])) == test_sha
        m["solved"] = m["tests_pass"] and m["test_file_untouched"]
        m.update({"bug": bug, "arm": arm, "run": i})
        print(f"  {bug:<15} {arm:<4} #{i}  solved={m['solved']!s:<5} failed_fixes={m['failed_fix_attempts']} "
              f"turns={m['turns']:<3} ${m['cost_usd']:.3f}  {m['seconds']}s", flush=True)
        return m
    finally:
        if not a.keep:
            shutil.rmtree(base, ignore_errors=True)


def wait_learned(space: str) -> List[str]:
    sp = memory.space_for(space)
    titles = []
    for src in sp.sources.list().sources:
        try:
            src = sp.sources.wait(src.id)
        except Exception:
            pass
        titles.append(f"{getattr(src, 'title', '')} [{getattr(src, 'status', '')}]")
    return titles


def summarize(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    def mean(rows, k):
        return round(statistics.mean(r[k] for r in rows), 4) if rows else None

    keys = ["cost_usd", "tokens", "output_tokens", "turns", "seconds", "fix_attempts", "failed_fix_attempts",
            "test_runs", "memory_calls"]
    out: Dict[str, Any] = {}
    for scope in sorted({r["bug"] for r in runs}) + ["ALL"]:
        rows = [r for r in runs if scope in ("ALL", r["bug"])]
        out[scope] = {}
        for arm in ("off", "on"):
            arm_rows = [r for r in rows if r["arm"] == arm]
            stats = {k: mean(arm_rows, k) for k in keys}
            stats["n"] = len(arm_rows)
            stats["solved_rate"] = mean([{"s": float(r["solved"])} for r in arm_rows], "s")
            stats["trap_tries"] = sum(len(r["traps_tried"]) for r in arm_rows)
            out[scope][arm] = stats
        off, on = out[scope]["off"], out[scope]["on"]
        out[scope]["saved_pct"] = {k: (round(100 * (off[k] - on[k]) / off[k]) if off[k] else None)
                                   for k in keys if k != "memory_calls" and off[k] is not None and on[k] is not None}
    return out


def table(summary: Dict[str, Any]) -> str:
    rows = ["| bug | memory | runs | solved | known traps tried | failed test runs after an edit | turns | tokens | cost | time |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for scope, s in summary.items():
        for arm in ("off", "on"):
            x = s[arm]
            rows.append(f"| {'**all**' if scope == 'ALL' else scope} | {arm.upper()} | {x['n']} | {x['solved_rate']:.0%} "
                        f"| {x['trap_tries']} | {x['failed_fix_attempts']:.2f} | {x['turns']:.1f} "
                        f"| {x['tokens']:,.0f} | ${x['cost_usd']:.3f} | {x['seconds']:.0f}s |")
    return "\n".join(rows)


def write_summary(out_dir: str, result: Dict[str, Any]) -> None:
    summary = result["summary"]
    md = (f"# teammem benchmark: {result['model']}, {result['runs_per_arm']} runs per arm, {result['date']}\n\n"
          f"{table(summary)}\n\n"
          "Known traps tried: edits that match a fix known to fail (bench/bugs/*/bug.json), summed over runs. "
          "Failed test runs after an edit include planned intermediate steps, since the prompt asks for small steps. "
          "Tokens include cache reads.\n\n"
          f"ON vs OFF, all bugs, % saved (negative: ON spent more): {json.dumps(summary['ALL']['saved_pct'])}\n\n"
          "Seed notes the ON runs could find:\n" + "\n".join(f"- {n}" for n in result.get("seed_notes", [])) + "\n")
    with open(os.path.join(out_dir, "summary.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print(md)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default="haiku")
    p.add_argument("--runs", type=int, default=3, help="runs per bug per arm")
    p.add_argument("--jobs", type=int, default=4, help="agents at once")
    p.add_argument("--bugs", default="", help="comma-separated; default: all")
    p.add_argument("--space", default="team_bench")
    p.add_argument("--fresh", action="store_true", help="erase --space first (it is the benchmark's own space)")
    p.add_argument("--skip-seed", action="store_true", help="measure against the space as it is")
    p.add_argument("--seed-only", action="store_true", help="seed the space, then stop (to look at what agents get)")
    p.add_argument("--erase", action="store_true", help="erase --space at the end")
    p.add_argument("--budget", type=float, default=1.0, help="max USD per agent run")
    p.add_argument("--timeout", type=int, default=900, help="max seconds per agent run")
    p.add_argument("--keep", action="store_true", help="keep each run's folder")
    p.add_argument("--report", metavar="DIR", help="rebuild summary.md from DIR/results.json and stop")
    a = p.parse_args(argv)
    if a.report:
        with open(os.path.join(a.report, "results.json"), encoding="utf-8") as f:
            result = json.load(f)
        result["summary"] = summarize(result["runs"])
        with open(os.path.join(a.report, "results.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        write_summary(a.report, result)
        return 0

    memory.load_dotenv(os.path.join(ROOT, ".env"))
    key = os.environ.get("GENIFFY_API_KEY", "")
    if not key or not shutil.which("claude"):
        print("Needs GENIFFY_API_KEY (environment or .env) and the claude CLI, signed in.")
        return 1
    os.environ["GENIFFY_SPACE"] = a.space
    bugs = load([b for b in a.bugs.split(",") if b])
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out_dir = os.path.join(RESULTS, f"{stamp}-{a.model}")
    logs = os.path.join(out_dir, "logs")
    os.makedirs(logs, exist_ok=True)

    if a.fresh:
        memory.forget(a.space)
        time.sleep(3)
    seeds: List[Dict[str, Any]] = []
    if not a.skip_seed:
        print(f"SEED: one agent per bug, writing to {a.space}", flush=True)
        with ThreadPoolExecutor(a.jobs) as pool:
            seeds = list(pool.map(lambda b: run_one(b, bugs[b], "seed", 0, a, key, logs), bugs))
    print("waiting for Geniffy to learn the seed notes...", flush=True)
    notes = wait_learned(a.space)
    for n in notes:
        print("   ", n)

    if a.seed_only:
        with open(os.path.join(out_dir, "seed.json"), "w", encoding="utf-8") as f:
            json.dump({"model": a.model, "space": a.space, "seed_runs": seeds, "seed_notes": notes}, f, indent=2)
        print(f"seeded {a.space}; results: {out_dir}")
        return 0

    jobs = [(b, arm, i) for b in bugs for arm in ("off", "on") for i in range(1, a.runs + 1)]
    print(f"MEASURE: {len(jobs)} runs, {a.jobs} at a time", flush=True)
    with ThreadPoolExecutor(a.jobs) as pool:
        runs = list(pool.map(lambda j: run_one(j[0], bugs[j[0]], j[1], j[2], a, key, logs), jobs))

    summary = summarize(runs)
    result = {"model": a.model, "runs_per_arm": a.runs, "space": a.space, "date": stamp, "bugs": list(bugs),
              "prompt_suffix": SUFFIX, "seed_runs": seeds, "seed_notes": notes, "runs": runs, "summary": summary}
    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    write_summary(out_dir, result)
    print(f"results: {out_dir}")
    if a.erase:
        memory.forget(a.space)
    return 0


if __name__ == "__main__":
    sys.exit(main())
