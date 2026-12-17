"""memory.py: the only file that talks to Geniffy.

Everything else (the CLI, the demo agents, the tests) calls the functions here.
The key is read from GENIFFY_API_KEY by the SDK; it is never passed around, printed or saved.

Core four (the shape every Buildathon project uses):
    space_for(team)            -> the shared project space for the team
    recall(team, cue)          -> briefing text for the start of a session
    remember(team, text, ...)  -> save a decision, fix, dead end or handoff
    forget(team)               -> erase the whole team space (cannot be undone)

PS-05 helpers, built on the same space:
    record_attempt / known_attempts   -> dead ends and working fixes, searched before any fix
    handoff                           -> done / next / broken at the end of a session
    correct                           -> when a fix stops working
    context / list_memories           -> "What do you remember?"
    save_run / match_skills           -> agent transcripts (Geniffy learns skills + attempts) and skill cards
    make_key / list_keys              -> one key per teammate, limited to the team space
"""
from __future__ import annotations

import logging
import os
import re
from datetime import date, datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

log = logging.getLogger("teammem")

NOTHING_YET = "Nothing is known about this project yet."
DEFAULT_SPACE = "team_ps05"

_client = None  # one shared client per process, made on first use


def load_dotenv(path: str = ".env") -> None:
    """Load GENIFFY_SPACE, TEAMMEM_AGENT etc. from ./.env into the environment (already-set values win).
    The SDK itself reads GENIFFY_API_KEY from ./.env; nothing here prints or stores it."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                name, value = line.split("=", 1)
                os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


def read_only() -> bool:
    """TEAMMEM_READ_ONLY=1: searches and briefings work, saves are skipped. For benchmarks (every run sees the
    same memory) and for trying teammem on a team space without changing it."""
    return os.environ.get("TEAMMEM_READ_ONLY", "") == "1"


def _not_saved(title: Optional[str] = None, labels: Optional[Dict[str, str]] = None):
    from types import SimpleNamespace

    log.info("read-only: not saved")
    return SimpleNamespace(id="read-only (not saved)", title=title or "", labels=dict(labels or {}), status="read-only")


def team_space() -> str:
    """The team's space name, e.g. team_ps05. Set GENIFFY_SPACE to change it."""
    return os.environ.get("GENIFFY_SPACE", DEFAULT_SPACE).strip() or DEFAULT_SPACE


def _geniffy():
    global _client
    if _client is None:
        from geniffy import Geniffy  # imported here so offline tests never need a key

        _client = Geniffy(integration="ps05-teammem/0.1.0")  # reads GENIFFY_API_KEY
    return _client


def _logged(what: str, fn, *args, **kwargs):
    """Run one Geniffy call; on failure log the message and the X-Request-ID, then re-raise."""
    from geniffy import GeniffyError

    try:
        return fn(*args, **kwargs)
    except GeniffyError as e:
        log.warning("geniffy %s failed: %s (request %s)", what, getattr(e, "message", e), getattr(e, "request_id", None))
        raise


# ── the core four ────────────────────────────────────────────────────────────────────────────


def space_for(team: Optional[str] = None):
    """The team's one shared project space. Never the client itself (that is the account owner's memory)."""
    return _geniffy().space(team or team_space())


def recall(team: Optional[str], cue: str, project: Optional[str] = None, budget_chars: int = 6000) -> str:
    """Briefing for the start of a session: project state, handoff, lessons, dead ends, related memories.
    Falls back to NOTHING_YET when empty or when Geniffy can't be reached, so the agent can still work."""
    from geniffy import GeniffyError

    try:
        text = _logged("briefing", space_for(team).briefing, project=project, cue=cue[:4000], budget_chars=budget_chars)
    except GeniffyError:
        return NOTHING_YET + " (Geniffy could not be reached; see the log for the request id.)"
    return text.strip() or NOTHING_YET


def remember(team: Optional[str], text: str, *, title: Optional[str] = None, external_id: Optional[str] = None,
             labels: Optional[Dict[str, str]] = None, wait: bool = False):
    """Save one short note to the team space. Returns the Source. wait=True blocks until it is learned (≤ ~1 min)."""
    if read_only():
        return _not_saved(title, labels)
    mem = space_for(team)
    src = _logged("remember", mem.memories.add, text, title=title, external_id=external_id, labels=labels)
    if wait:
        src = _logged("wait", mem.sources.wait, src.id)
    return src


def forget(team: Optional[str]) -> Dict[str, Any]:
    """Erase everything in the team space. Cannot be undone. Needs your whole-account key, not a teammate key."""
    return _logged("forget_space", _geniffy().forget_space, team or team_space())


# ── dead ends and working fixes ──────────────────────────────────────────────────────────────

# A machine-readable tag inside each attempt note, so the raw saved text can be matched exactly
# (search_full's `saved` returns it word for word, even before Geniffy has finished learning).
_TAG = re.compile(r"\[attempt bug=(?P<bug>[\w.-]+) fix=(?P<fix>[\w.-]+) result=(?P<result>\w+)\]")


def _attempt_id(bug: str, fix: str) -> str:
    return f"attempt:{bug}:{fix}"


def record_attempt(team: Optional[str], *, bug: str, fix: str, result: str, what: str, why: str,
                   agent: str, project: str = "demo", wait: bool = False):
    """Save one fix attempt. result: failed | worked | stopped_working.
    Same bug+fix again replaces the earlier note (external_id), so the latest outcome wins."""
    assert result in ("failed", "worked", "stopped_working"), result
    headline = {"failed": "DEAD END - do not retry", "worked": "WORKING FIX",
                "stopped_working": "FIX STOPPED WORKING"}[result]
    text = (f"{headline} for bug '{bug}': fix '{fix}' ({what}). Result: {result}. {why} "
            f"Recorded by {agent} on {date.today().isoformat()}. "
            f"[attempt bug={bug} fix={fix} result={result}]")
    return remember(team, text, title=f"{headline}: {bug} / {fix}", external_id=_attempt_id(bug, fix),
                    labels={"project": project, "type": "attempt", "bug": bug, "fix": fix, "result": result},
                    wait=wait)


def known_attempts(team: Optional[str], *, bug: str, error: str, candidates: Iterable[str]) -> Dict[str, Dict[str, Any]]:
    """Search what was tried before, for this bug and error. Returns {fix: {"result", "found_by", "text"}}.

    1. search_full(error): what any agent would do. Exact tags are read from `saved` (raw text) and
       from learned memories.
    2. For candidates the search didn't surface, an exact lookup by external_id, so a dead end is never
       missed because of ranking.
    """
    from geniffy import NotFoundError

    mem = space_for(team)
    found: Dict[str, Dict[str, Any]] = {}
    res = _logged("search", mem.search_full, f"{bug}: {error}"[:2000], limit=20)
    texts = [str(s.get("text") or "") for s in res.get("saved", [])] + [m.text for m in res.get("memories", [])]
    for t in texts:
        for m in _TAG.finditer(t):
            if m["bug"] == bug and m["fix"] not in found:
                found[m["fix"]] = {"result": m["result"], "found_by": "search", "text": t}
    for fix in candidates:
        if fix in found:
            continue
        try:
            src = mem.sources.get(external_id=_attempt_id(bug, fix))
        except NotFoundError:  # never tried: the normal case, not an error
            continue
        if src.labels.get("result"):
            found[fix] = {"result": src.labels["result"], "found_by": "lookup", "text": src.title}
    return found


def find_memory_about(team: Optional[str], query: str, must_contain: str, prefer: Iterable[str] = ()):
    """The learned memory (with its id) that mentions must_contain, for correct(). Among those, one that also
    says a word from prefer (e.g. "working fix") wins over ranking, so the claim itself is corrected and not
    a true bit of history such as "the tests passed after the fix"."""
    hits = [m for m in _logged("search", space_for(team).search, query, limit=25)
            if must_contain.lower() in m.text.lower() and getattr(m, "status", "current") != "struck"]
    for m in hits:
        if any(w.lower() in m.text.lower() for w in prefer):
            return m
    return hits[0] if hits else None


def correct(team: Optional[str], memory_id: int, text: str) -> Dict[str, Any]:
    """A memory is wrong (e.g. a fix stopped working): mark it and learn the right one. History is kept."""
    if read_only():
        return {"read_only": True}
    return _logged("correct", space_for(team).memories.correct, int(memory_id), text)


# ── handoff ──────────────────────────────────────────────────────────────────────────────────


def handoff(team: Optional[str], *, agent: str, done: str, next: str, broken: str, project: str = "demo",
            wait: bool = False):
    """End-of-session handoff. One live handoff per project: each new one replaces the last."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    text = (f"HANDOFF for project {project} from {agent} at {now}.\n"
            f"DONE: {done}\nNEXT: {next}\nBROKEN: {broken}")
    return remember(team, text, title=f"Handoff: {project}", external_id=f"handoff:{project}",
                    labels={"project": project, "type": "handoff"}, wait=wait)


# ── "What do you remember?" ──────────────────────────────────────────────────────────────────


def context(team: Optional[str], question: str) -> str:
    return _logged("context", space_for(team).context, question)


def list_memories(team: Optional[str], limit: int = 50):
    return _logged("list", space_for(team).memories.list, limit=limit).memories


# ── agent runs and skills (Review) ───────────────────────────────────────────────────────────


def save_run(team: Optional[str], run_id: str, messages: List[Dict[str, Any]], *, title: str, project: str = "demo"):
    """Save an agent's transcript (tool calls and results included). From runs like this Geniffy learns
    skills and attempts; with Review on, a person approves a skill before teammates' agents get it."""
    if read_only():
        return _not_saved(title)
    return _logged("session.save", space_for(team).session(run_id, title=title, labels={"project": project}).save,
                   messages)


def match_skills(team: Optional[str], error: str, command: Optional[str] = None, project: Optional[str] = None):
    """Approved skill cards that bear on this error (empty while a skill still waits in Review)."""
    return _logged("skills.match", space_for(team).skills.match, error, command=command, project=project)


# ── keys: one per teammate, limited to the team space ────────────────────────────────────────


def make_key(team: Optional[str], name: str, expires_at: Optional[str] = None):
    """Needs your whole-account key. Returns a Key; .key is shown once, never again."""
    return _logged("keys.create", space_for(team).keys.create, name=name, expires_at=expires_at)


def list_keys(team: Optional[str]):
    return _logged("keys.list", space_for(team).keys.list)
