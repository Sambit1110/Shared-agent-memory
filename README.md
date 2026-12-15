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

The agents need no app code. They connect over MCP and follow [AGENTS.md](AGENTS.md). The Python package
here is for the team's admin tasks (keys, forget), a shell fallback for agents, and a reproducible demo with a counter.

## Where Geniffy is used

| File | What it does with Geniffy |
|---|---|
| [teammem/memory.py](teammem/memory.py) | **The only file that calls Geniffy.** `space_for`, `recall` (briefing), `remember`, `forget`, plus `record_attempt` / `known_attempts` (dead ends via `search_full` + exact `sources.get(external_id=)`), `handoff`, `correct` (`memories.correct`), `context`, `save_run` (`session().save` → Geniffy learns skills and attempts), `match_skills`, `make_key` (`space(team).keys.create`). Logs the X-Request-ID on errors. |
| [AGENTS.md](AGENTS.md) / [CLAUDE.md](CLAUDE.md) | The session protocol every agent follows: briefing first, search before a fix, record dead ends, correct, handoff. |
| [.mcp.json](.mcp.json), [.cursor/mcp.json](.cursor/mcp.json), [.codex/config.toml](.codex/config.toml), [opencode.json](opencode.json) | The Geniffy MCP server for each tool. The key comes from `GENIFFY_API_KEY` in the environment and is never written in the file. |
| [teammem/cli.py](teammem/cli.py) | `python -m teammem brief/search/dead-end/worked/handoff/context/list/correct/keys/forget`. |
| [demo/agent.py](demo/agent.py), [demo/run_demo.py](demo/run_demo.py) | Scripted agents that follow AGENTS.md against a real bug, with memory ON and OFF, and the counter. |
| [tests/test_live.py](tests/test_live.py) | Live round trip: write → `sources.wait` → briefing finds it → erase the space. |

## Setup

Needs Python 3.9+.

```bash
python3 -m venv .venv && source .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

```bash
cp .env.example .env
```

### 1. Admin: one team space, one key per teammate
Sign up at https://geniffy.com/app?signup=1 and create **your** key at https://geniffy.com/app/keys. Put it in
`.env` as `GENIFFY_API_KEY`. Then make a key for each teammate, limited to the team space:

```bash
python -m teammem keys create --name Priya --expires 2027-01-31
```

The key is printed once. Send it to the teammate privately. They put it in **their own** `.env` / shell as
`GENIFFY_API_KEY`. List the keys with `python -m teammem keys list`.

Then turn on **Approve everything first** in Skills → Review for `team_ps05`: https://geniffy.com/app/skills/review.
Skills Geniffy learns from sessions wait there until a person approves them.

### 2. Each teammate: connect your agent with your teammate key
Export the key in the shell you start the agent from. MCP configs read the environment, not `.env`:

```bash
set -a; source .env; set +a
```

Pick **one** of the two routes per tool:

- **MCP config (already in this repo).** Claude Code reads [.mcp.json](.mcp.json), Cursor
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

This runs four scenes:
1. **SAVE.** Agent A ("Claude Code") hits the `inr-parse` bug in [demo/inr_app](demo/inr_app). It tries
   `strip-rupee-sign` (fails on `-₹50`), then `float-regex` (fails on `Rs. 99.99`), then `regex-extract` (passes). It records
   each outcome and leaves a handoff.
2. **BASELINE.** A fresh Agent B ("Cursor") with memory OFF repeats both dead ends.
3. **RETURN · RETRIEVE · CONTINUE.** The same fresh Agent B with memory ON reads the briefing. It finds A's attempts
   by searching for the error, skips both dead ends and applies the working fix first.
4. **Counter:**

```
                          memory OFF       memory ON   saved
  fix attempts                     3               1       2
  test runs                        4               2       2
  ► Memory saved 2 of 3 fix attempts (67%)
```

Then:

```bash
python demo/run_demo.py regress
```

A week later, a new SMS format (`₹1.5 lakh`) breaks the remembered fix. Agent C ("Codex") tries it first, sees it
fail, records `FIX STOPPED WORKING` and calls **`correct()`** on the learned "works" memory.

To see what the team space remembers, or to erase it:

```bash
python -m teammem context "What do we know about the INR parser bug?"
```

```bash
python demo/run_demo.py reset --yes
```

The erase cannot be undone and needs your whole-account key.

**What is real and what is scripted.** Every test run is real (`python -m unittest` in a fresh copy of the
buggy app), and every memory read and write goes to Geniffy. Only *which fix to try next* is scripted, the way a
fresh agent tends to try the smallest change first, so the counter is the same each run.

### For the 3-minute video, with real agents
1. Claude Code: "Fix bug inr-parse in demo/inr_app; follow AGENTS.md." It calls `briefing`, works through the
   fixes, records dead ends with `remember`, and ends with a handoff.
2. Close it. Open **Cursor** (a different tool) on the same repo: "parse_inr crashes on bank SMS amounts, fix it."
   Show its `briefing` / `search` calls bringing back A's dead ends and the handoff, and Cursor going straight to
   the working fix.
3. Cut to `python demo/run_demo.py counter` for the number. Show Skills → Review with a learned skill waiting
   for approval.

## Checklist
- [x] Save, return, retrieve, continue: scenes 1 and 3, and the real-agent video flow
- [x] Geniffy in the core flow: briefing, search, attempts, handoff and correct all go through [teammem/memory.py](teammem/memory.py)
- [x] Path 2: one shared space, a key per teammate limited to it (`teammem keys create`)
- [x] Search before a fix, skip dead ends; handoff of done / next / broken; one number: fix attempts saved
- [x] `GENIFFY_API_KEY` only in the terminal and server-side code; `.env` is git-ignored; [.env.example](.env.example) included
- [x] Test data only: the demo stores bug notes, never keys or personal data
- [x] Bonus: `correct()` when a fix stops working, `forget`, and Review turned on for the team space (manual toggle, step 1)
