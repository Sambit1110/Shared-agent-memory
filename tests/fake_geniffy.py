"""An in-memory stand-in for the Geniffy client, shaped like geniffy 0.8.0, for offline tests.
It only stores and returns text; it does not imitate Geniffy's learning or ranking."""
from itertools import count
from types import SimpleNamespace

from geniffy import NotFoundError

_ids = count(1)


class _Space:
    def __init__(self):
        self.sources = _Sources(self)
        self.memories = _Memories(self)
        self.skills = SimpleNamespace(match=lambda *a, **k: [])
        self.rows = []          # [{id, mid, text, title, external_id, labels}]
        self.corrections = []   # [(memory_id, text)]
        self.runs = []

    def briefing(self, *, project=None, cue="", budget_chars=6000):
        return "\n".join(r["text"] for r in reversed(self.rows))[:budget_chars]

    def search_full(self, q, *, limit=10, kind=None, labels=None):
        return {"memories": [], "saved": [{"text": r["text"], "status": "learned", "source": r["id"]}
                                          for r in self.rows][:limit],
                "lessons": [], "episodes": [], "intentions": []}

    def search(self, q, *, limit=10, kind=None, labels=None):
        return [SimpleNamespace(id=r["mid"], text=r["text"]) for r in self.rows][:limit]

    def context(self, question, **kw):
        return self.briefing(cue=question)

    def session(self, run_id, *, title=None, labels=None, timezone=None):
        return SimpleNamespace(save=lambda messages: self.runs.append((run_id, list(messages))))


class _Memories:
    def __init__(self, space):
        self.s = space

    def add(self, text=None, *, title=None, external_id=None, labels=None, **kw):
        self.s.rows = [r for r in self.s.rows if not (external_id and r["external_id"] == external_id)]
        row = {"id": f"src_{next(_ids)}", "mid": next(_ids), "text": text, "title": title or "",
               "external_id": external_id, "labels": dict(labels or {})}
        self.s.rows.append(row)
        return SimpleNamespace(id=row["id"], title=row["title"], labels=row["labels"], done=True)

    def correct(self, memory_id, text):
        self.s.corrections.append((memory_id, text))
        return {"ok": True}


class _Sources:
    def __init__(self, space):
        self.s = space

    def wait(self, source_id, **kw):
        return SimpleNamespace(id=source_id, done=True)

    def get(self, source_id=None, *, external_id=None):
        for r in self.s.rows:
            if r["external_id"] == external_id or r["id"] == source_id:
                return SimpleNamespace(id=r["id"], title=r["title"], labels=r["labels"])
        raise NotFoundError("not found", status=404, code="not_found")


class FakeGeniffy:
    def __init__(self):
        self.spaces = {}
        self.forgotten = []

    def space(self, name):
        return self.spaces.setdefault(name, _Space())

    def forget_space(self, name):
        self.forgotten.append(name)
        self.spaces.pop(name, None)
        return {"forgotten": name}
