# TeamMem: shared memory for coding agents (Buildathon 2026 · PS-05)

**Who it helps.** Student teams and small startups that build with several coding agents at once
(Claude Code, Cursor, Codex, OpenCode).

**What was broken.** Every agent session starts blank. A fresh agent re-reads the code, retries the fixes a
teammate's agent already proved wrong, and asks the developer again, so the team pays twice in time and tokens.

**What changes.** Every agent on the team reads and writes one shared Geniffy project space. A session opens with
a briefing (the last handoff, the dead ends, the working fixes). It searches before any fix, skips the known
dead ends, and records what it tried. It ends with a handoff (done, next, broken). In the demo, a fresh agent in a
different tool fixes the same bug in **1 fix attempt instead of 3**.

## How it works

```
 Claude Code ─┐                                   ┌─ briefing(cue=task)      session start
 Cursor ──────┤  MCP: https://api.geniffy.com/mcp │  search(error)            before every fix
 Codex ───────┼──────────────────────────────────►│  remember(...)            dead end / working fix / decision
 OpenCode ────┘  Authorization: Bearer <teammate  │  correct(memory:n, ...)   a fix stopped working
                 key, limited to team_ps05>       └─ remember(handoff)        session end: done/next/broken
                                 │
                       one Geniffy space: team_ps05   (Review: a person approves learned skills)
```

The agents need no app code. They connect over MCP and follow [AGENTS.md](AGENTS.md). In Claude Code, hooks make it
automatic: the briefing arrives on its own, and each session is saved when it ends. The Python package sets this
up in any project (`teammem init`), checks it (`teammem doctor`), handles the team's admin tasks (keys, forget),
gives agents a shell fallback, and runs a reproducible demo with a counter.

## Where Geniffy is used

| File | What it does with Geniffy |
|---|---|
| [teammem/memory.py](teammem/memory.py) | **The only file that calls Geniffy.** `space_for`, `recall` (briefing), `remember`, `forget`, plus `record_attempt` / `known_attempts` (dead ends via `search_full` + exact `sources.get(external_id=)`), `handoff`, `correct` (`memories.correct`), `context`, `save_run` (`session().save` → Geniffy learns skills and attempts), `match_skills`, `make_key` (`space(team).keys.create`). Logs the X-Request-ID on errors. |
| [AGENTS.md](AGENTS.md) / [CLAUDE.md](CLAUDE.md) | The session protocol every agent follows: briefing first, search before a fix, record dead ends, correct, handoff. |
| [.mcp.json](.mcp.json), [.cursor/mcp.json](.cursor/mcp.json), [.codex/config.toml](.codex/config.toml), [opencode.json](opencode.json) | The Geniffy MCP server for each tool. The key comes from `GENIFFY_API_KEY` in the environment and is never written in the file. |
| [teammem/hooks.py](teammem/hooks.py) | Claude Code hooks. **SessionStart**: the briefing goes into the agent's context. **First prompt**: `search_full` with the task, so the matching dead ends and fixes come in before any code is read. **SessionEnd**: the transcript, secrets removed, goes to `session().save` so Review and skills have something to learn from, plus a handoff if the agent edited files and left none. |
| [teammem/install.py](teammem/install.py) | `teammem init` writes the MCP configs, AGENTS.md, CLAUDE.md, the hooks and .gitignore, merging with what is there. `teammem doctor` checks the key (`me()`), its space, the MCP handshake, each config and the hooks. |
| [teammem/cli.py](teammem/cli.py) | `teammem init/doctor/brief/search/dead-end/worked/handoff/context/list/correct/keys/forget`. |
| [demo/agent.py](demo/agent.py), [demo/run_demo.py](demo/run_demo.py) | Scripted agents that follow AGENTS.md against a real bug, with memory ON and OFF, and the counter. |
| [tests/test_live.py](tests/test_live.py) | Live round trip: write → `sources.wait` → briefing finds it → erase the space. |

## Setup

Needs Python 3.9+.

```bash
python3 -m venv .venv && source .venv/bin/activate
```

```bash
pip install -e .
```

This installs the `teammem` command. From a clone, `python -m teammem` works too.

```bash
cp .env.example .env
```

### 1. Admin: one team space, one key per teammate
Sign up at https://geniffy.com/app?signup=1 and create **your** key at https://geniffy.com/app/keys. Put it in
`.env` as `GENIFFY_API_KEY`. Then make a key for each teammate, limited to the team space:

```bash
teammem keys create --name Priya --expires 2027-01-31
```

The key is printed once. Send it to the teammate privately. They put it in **their own** `.env` / shell as
`GENIFFY_API_KEY`. List the keys with `teammem keys list`.

Then turn on **Approve everything first** in Skills → Review for `team_ps05`: https://geniffy.com/app/skills/review.
Skills Geniffy learns from sessions wait there until a person approves them.

### 2. Each teammate: connect your project
In the project your agents work on, not this repo:

```bash
teammem init
```

```bash
teammem doctor
```

`init` writes the geniffy MCP server for Claude Code, Cursor, Codex and OpenCode, adds the protocol to AGENTS.md
in a marked block, and installs the Claude Code hooks in `.claude/settings.local.json`. It keeps your other servers,
hooks and rules, and running it again changes nothing. It never writes a key: put your teammate key in `.env` as
`GENIFFY_API_KEY`, then run `doctor`. It checks every link and says how to fix a broken one. The usual problem:
the key is in `.env` but not exported, so every MCP call fails with a 401. Start your agent from a shell where it is
exported:

```bash
set -a; source .env; set +a
```

The Claude Code hooks read `.env` themselves, so the briefing still arrives when MCP can't connect. In that case,
the briefing tells the agent to use the shell fallback for the session. Set `TEAMMEM_SAVE_SESSIONS=0` in `.env`
to keep sessions from being saved, and `TEAMMEM_PROJECT` to name the project (default: the folder's name).

Two routes per tool:

- **MCP config (written by `teammem init`).** Claude Code reads [.mcp.json](.mcp.json), Cursor
  [.cursor/mcp.json](.cursor/mcp.json), OpenCode [opencode.json](opencode.json). Codex reads
  [.codex/config.toml](.codex/config.toml) once the folder is trusted, or copy that block into `~/.codex/config.toml`.
  In Claude Code, `/mcp` should show `geniffy` connected.
- **Geniffy plugins** (they also save each session automatically, which is what Skills and Review learn from).
  In Claude Code, send `/plugin marketplace add Geniffy/geniffy-claude-code`, then `/plugin install geniffy@geniffy`.
  For the other tools, see https://docs.geniffy.com/mcp. **Do not run `/geniffy:login`** for the team: a browser
  sign-in reaches only your personal memory. With `GENIFFY_API_KEY` set to your teammate key, the plugin uses the
  team space instead.

## Run the demo

Offline, no key (fake client):

```bash
python -m unittest discover -s tests -v
```

Live against Geniffy. Use a throwaway space for a clean recording:

```bash
export GENIFFY_SPACE=team_ps05_demo
```

```bash
python demo/run_demo.py all
```

The bug is in [demo/ledger_app/money.py](demo/ledger_app/money.py): a split-bill ledger is off by a paisa,
because the payment gateway sends amounts as floats and `to_paise()` does `int(amount * 100)` (`1.15 * 100` is
`114.999…`). [test_money.py](demo/ledger_app/test_money.py) expects whole paise, with half a paisa rounding away
from zero, as the bank does.

This runs four scenes:
1. **SAVE.** Agent A ("Claude Code") reproduces the bug and tries `round-float`, i.e. `round(amount * 100)`.
   That fails on `1.005`, because the float is `100.4999…` and `round` uses banker's rounding. Next it tries
   `decimal-from-float`, which reuses the existing `as_decimal()` helper and rounds half up. That fails too:
   `Decimal(1.005)` is `1.00499…`. Then `decimal-str-half-up`, i.e. `Decimal(str(amount))` rounded half up,
   passes. The three fixes are in [demo/fixes](demo/fixes). Agent A records each outcome and leaves a handoff.
2. **BASELINE.** A fresh Agent B ("Cursor") with memory OFF repeats both dead ends.
3. **RETURN · RETRIEVE · CONTINUE.** The same fresh Agent B with memory ON reads the briefing. It finds A's attempts
   by searching for the error, skips both dead ends and applies the working fix first.
4. **Counter:**

```
                                    memory OFF             memory ON   saved
  fix attempts                               3                     1       2
  test runs                                  4                     2       2
  ► Memory saved 2 of 3 fix attempts (67%)
```

Then:

```bash
python demo/run_demo.py regress
```

A week later, gateway v2 starts sending amounts as strings like `"1,005.50"`, which breaks the remembered fix.
Agent C ("Codex") tries it first, sees it fail, records `FIX STOPPED WORKING` and calls **`correct()`** on the
learned "this is the working fix" memory.

To see what the team space remembers, or to erase it:

```bash
python -m teammem context "What do we know about the paise-rounding bug?"
```

```bash
python demo/run_demo.py reset --yes
```

The erase cannot be undone and needs your whole-account key.

**What is real and what is scripted.** Every test run is real (`python -m unittest` in a fresh copy of the
buggy app), and every memory read and write goes to Geniffy. Only *which fix to try next* is scripted, so the
counter is the same each run. The order follows what real agents did, below.

## What real agents did

We ran real Claude Code (`claude -p`) as Agent A, connected over MCP with a teammate key limited to `team_ps05`.
Each run used the same prompt: "the ledger is off by a paisa … make the smallest plausible change first, run the
tests after every change, follow AGENTS.md".

| Run | Bug | Model | Fixes that failed | What it saved |
|---|---|---|---|---|
| 1 | paisa rounding | Opus 5.5 | **1**: `round(amount * 100)` failed the half-paisa cases | `DEAD END` + `WORKING FIX` notes in the AGENTS.md format, and a handoff |
| 2 | paisa rounding | Haiku 5.5 | 0: went straight to `Decimal(str(amount))` | `WORKING FIX` and a handoff |
| 3 | earlier rupee-parsing bug | Opus 5.5 | 0: fixed it in two small steps | `WORKING FIX` and a handoff |

In every run the agent followed the protocol: `briefing` first, then `search` and `skills` before each fix,
notes with the exact `[attempt …]` tag, and a handoff under the key `handoff:demo`.

Current models read the code and tests before editing, so they rarely fall into textbook traps. On a small bug,
dead ends are real but not guaranteed. That's why the counter comes from the scripted run.

### Cross-tool run: Claude Code, then OpenCode
Then two real agents in two different tools ran on the paisa bug, one after the other. Each had its own
teammate key limited to `team_ps05` and its own fresh checkout, and both got the same prompt.

| | Agent A: Claude Code (Opus 5.5) | Agent B: OpenCode (`big-pickle`) |
|---|---|---|
| memory at start | empty | A's 3 notes |
| fix attempts | 2: `round()` failed, then `Decimal(str(amount))` passed | **1**: `Decimal(str(amount))` passed |
| test runs | 3 | **1** |
| dead ends repeated | n/a | **0**: it skipped `round()` because memory marked it a dead end |
| time | 40 s | 52 s |

Agent A called `briefing`, `search` and `skills`. It hit the `round()` dead end and saved a `DEAD END`, a
`WORKING FIX` and a handoff. Agent B's `briefing` and `search` returned those notes, and it said so ("Memory shows a
WORKING FIX (decimal-str-half-up) and a DEAD END (round-float)"). It skipped `round()` and applied the working fix
first. Then it saved its own `WORKING FIX` and replaced the handoff under the same `handoff:demo` key. With memory
the second agent saved **1 fix attempt and 2 test runs**. This is one run, so the number may differ next time.

Two more things we learned:
- **Over MCP alone, Geniffy saves only the notes, not the session.** Skills, failed attempts and Review need saved
  sessions. In Claude Code, teammem's SessionEnd hook now saves them. For the other tools, use their Geniffy plugin
  with a teammate key in `GENIFFY_API_KEY`.
- **Deleting a space's notes leaves its project summary.** The briefing's "where things stand" summary for a project
  stays until a newer session updates it. Erase the space for a truly clean start.

### Benchmark: memory off vs on, real agents
[bench/](bench/README.md) runs real Claude Code agents on four trap bugs: each bug has fixes that look right but
fail. Fresh agents get each bug with no teammem (OFF), or with teammem and a teammate's notes (ON). On Haiku 5.5,
3 runs per arm, every run solved its bug. Without memory, agents tried a known failing fix 3 times in 12 runs;
with memory, 0 times. Memory also cost about 2 more turns a run ($0.002 on Haiku), so on bugs the model already
gets right it is overhead. The first version of the hooks saved nothing at all, and the benchmark showed why:
the useful notes weren't reaching the agent. Details and the full tables are in [bench/README.md](bench/README.md).

### Hooks, tested live
In a fresh project, after `teammem init`, we ran real Claude Code (Haiku 5.5) with **no MCP server at all** and the
key only in `.env`, so memory could reach the agent only through the hooks. The space held one `DEAD END`
(`round-float`).
- **Run 1.** The agent said "Team memory says `round(amount * 100)` already failed, so I'll skip that". It fixed
  the bug, then recorded the working fix and a handoff through the shell fallback the briefing pointed it to. The
  SessionEnd hook saved the whole session (16 messages) to the space.
- **Run 2,** on the buggy code again. The hooks brought in the dead end and the working fix. The agent applied the
  fix with one edit, and the tests passed the first time.

### For the 3-minute video, with real agents
1. Erase the space so the agents start blank (`python -m teammem --space team_ps05 forget --yes`; this also revokes keys limited to
   it). Make a teammate key per agent, for example `python -m teammem --space team_ps05 keys create --name agent-a`, and start each
   agent in its own fresh checkout from a shell where `GENIFFY_API_KEY` is that key. The first time interactive
   Claude Code opens the folder, it asks you to approve the `geniffy` server from `.mcp.json`.
2. **Agent A, in Claude Code:** "Our split-bill ledger is off by a paisa on some payments from the gateway.
   to_paise() in demo/ledger_app/money.py is where it goes wrong. Make test_money pass. Work in small steps: smallest
   plausible change first, run the tests after every change. Follow AGENTS.md; the bug's name is paise-rounding."
   Show its `briefing`, its `round()` attempt failing, the `DEAD END` note, the fix, and the handoff.
3. **Agent B, in OpenCode** (a different tool; Cursor or Codex work the same way) on a fresh checkout, same
   report. Show `briefing` / `search` returning A's dead end and handoff, and Agent B skipping `round()` and going
   straight to `Decimal(str(amount))`.
4. Cut to `python demo/run_demo.py counter` for the number, then `regress` for `correct()`. Show Skills → Review
   with approval turned on.

## Checklist
- [x] Save, return, retrieve, continue: scenes 1 and 3, and the real-agent video flow
- [x] Geniffy in the core flow: briefing, search, attempts, handoff and correct all go through [teammem/memory.py](teammem/memory.py)
- [x] Path 2: one shared space, a key per teammate limited to it (`teammem keys create`)
- [x] Search before a fix, skip dead ends; handoff of done / next / broken; one number: fix attempts saved
- [x] `GENIFFY_API_KEY` only in the terminal and server-side code; `.env` is git-ignored; [.env.example](.env.example) included
- [x] Test data only: the demo stores bug notes, never keys or personal data
- [x] Bonus: `correct()` when a fix stops working, `forget`, and Review turned on for the team space (manual toggle, step 1)

## License
[MIT](LICENSE). Geniffy itself is a separate service with its own terms.
