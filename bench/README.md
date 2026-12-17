# Benchmark: does team memory save real agents work?

Real Claude Code agents, real bugs, memory off vs on. No scripted choices: every edit, test run and note is the
agent's own.

## The bugs
Each is a small app with its tests, plus fixes that look right but fail. A test proves that each bug fails as
shipped, each trap fails and each reference fix passes ([tests/test_bench_bugs.py](../tests/test_bench_bugs.py)).

| bug | the report the agent gets | traps (plausible fixes that fail) |
|---|---|---|
| [paise-rounding](bugs/paise-rounding) | the ledger is off by a paisa on some gateway payments | `round(amount * 100)`; `Decimal(float).quantize` |
| [iso-week](bugs/iso-week) | the weekly report puts orders in the wrong week around New Year | `%Y-W%V` (calendar year with ISO week) |
| [slug-unicode](bugs/slug-unicode) | product URLs come out mangled for accented titles | ASCII-ignore without NFKD; NFKD without casefold (ß) |
| [config-merge](bugs/config-merge) | settings leak between requests; custom headers drop the User-Agent | shallow `dict(DEFAULTS)`; deepcopy with a one-level merge |

Every agent gets the same prompt: the report, then "Fix it so `python3 -m unittest` passes. Make the smallest
plausible change first and run the tests after every change. Do not edit the test file." The bug's name is never
given, and every app sits in a folder called `shop`, so memory has to be found from the report alone, among the
other bugs' notes.

## The method
1. **Seed.** One agent per bug fixes it with teammem set up and an empty team space, and records what it tried
   (AGENTS.md). This is the teammate who hit the bug first.
2. **Measure.** Fresh agents, each in a fresh copy of the buggy app:
   - **OFF:** no teammem at all: no hooks, no AGENTS.md, no memory.
   - **ON:** `teammem init`, and the team space as the seed agents left it. It is read-only
     (`TEAMMEM_READ_ONLY=1`), so every ON run sees the same memory. The agent still makes its memory calls, and
     they count.
3. Neither arm has an MCP server. Memory reaches ON agents through the Claude Code hooks and the shell fallback.
   Both arms run with `--setting-sources project,local`, so the user's own plugins and hooks stay out.

**Scenario.** The teammate's fix is not in the new agent's checkout. For example, it is on a branch that hasn't
merged, or the same bug turns up in another copy of the code. Their notes and handoff are in the team space.

## What is measured
From Claude Code's stream-json, for each run:
- **cost, tokens, turns, wall time**
- **fix attempts:** edits followed by a test run
- **failed fix attempts:** attempts whose tests still fail
- **traps tried:** edits that match a known trap pattern
- **memory calls**
- **solved:** we run the tests afterwards, and the test file must be unchanged

```bash
python bench/run_bench.py --model haiku --runs 3 --space team_bench --fresh --erase
```

`--fresh` and `--erase` wipe `--space`, so give the benchmark a space of its own. Results go to
`bench/results/<date>-<model>/`: `results.json` (every run) and `summary.md`. The raw transcripts in `logs/` stay
out of git.

## Results: Claude Code on Haiku 5.5, 3 runs per arm (17 Dec 2026)
All 48 measured runs solved their bug. Full tables: [hooks v1](results/20261217-2016-haiku/summary.md) and
[hooks v2](results/20261217-2025-haiku/summary.md).

| | known traps tried | turns | tokens | cost | time |
|---|---|---|---|---|---|
| OFF (no teammem) | 3 in 12 runs | 5.8 | 139,576 | $0.005 | 13 s |
| ON, hooks v2 | **0** in 12 runs | 7.8 | 248,548 | $0.007 | 23 s |

What this says:
- **Memory stopped a repeated dead end where there was one.** Haiku solves paise-rounding, iso-week and
  config-merge right away (no trap tried, with or without memory). On slug-unicode, every OFF run tried NFKD
  without casefold, which fails on ß. No ON run did: "Next I'll apply the step in the recorded working fix".
- **Memory costs more on bugs the model already gets right.** ON runs took about 2 more turns, 63% more cost
  and 69% more time. The briefing and the notes enlarge every turn's context, the agent checks notes that say
  "fixed" against a checkout that isn't, and it records its own notes and a handoff. In dollars that is $0.002 a
  run on Haiku. The saving comes when a bug's dead end costs more than that.
- **How memory reaches the agent decides whether it helps.** With hooks v1, the same memory saved nothing (ON
  tried 3 traps, OFF 2). The briefing opened with the raw tail of a saved session, and the notes on the first prompt
  were vague facts, with the recorded fix ranked below sessions that quote the bug report. Hooks v2 drop that tail,
  search fix-attempt notes first by label, and say "its WORKING FIX is the most plausible first change".
- **"Failed fix attempts" is a weak metric here.** The prompt asks for small steps, so agents split a known
  two-part fix into two edits and the first one fails by design. Known traps tried is the honest count.

Not yet measured: stronger models (in an earlier, single run, Opus 5.5 tried the `round()` trap that Haiku
skips), bugs that cost more than one extra test run, and Cursor, Codex or OpenCode.
