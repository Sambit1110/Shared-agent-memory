"""`teammem init` and `teammem doctor`: connect a project's agents to the team space, and check the connection.

init writes, merging with what is already there (other MCP servers and hooks are kept; running it twice changes
nothing):
    .mcp.json, .cursor/mcp.json, .codex/config.toml, opencode.json   the geniffy MCP server, key from the environment
    AGENTS.md (a marked block), CLAUDE.md (@AGENTS.md)               the session protocol
    .claude/settings.local.json                                      Claude Code hooks (briefing in, session out)
    .gitignore, .env.example, .env (empty key)                       the key stays out of git
It never writes a key. doctor checks each link and says how to fix what is broken.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from . import memory

MCP_URL = "https://api.geniffy.com/mcp"
BEGIN, END = "<!-- teammem:start -->", "<!-- teammem:end -->"
HOOKS = {  # Claude Code event -> (teammem hook, timeout in seconds)
    "SessionStart": ("session-start", 30),
    "UserPromptSubmit": ("prompt", 20),
    "SessionEnd": ("session-end", 30),  # a timeout raises Claude Code's 1.5 s SessionEnd budget
}
TOOLS = {  # name -> (MCP config file, command that shows it is installed, app folders)
    "claude": (".mcp.json", "claude", []),
    "cursor": (".cursor/mcp.json", "cursor", ["/Applications/Cursor.app", "~/.cursor"]),
    "codex": (".codex/config.toml", "codex", []),
    "opencode": ("opencode.json", "opencode", []),
}
KEY_REF = {  # how each tool reads the key from the environment
    "claude": "Bearer ${GENIFFY_API_KEY}",
    "cursor": "Bearer ${env:GENIFFY_API_KEY}",
    "opencode": "Bearer {env:GENIFFY_API_KEY}",
}
CODEX_BLOCK = (f'[mcp_servers.geniffy]\nurl = "{MCP_URL}"\nbearer_token_env_var = "GENIFFY_API_KEY"\n')
GITIGNORE = [".env", ".env.*", "!.env.example", ".claude/settings.local.json"]
ENV_EXAMPLE = ("# Your own teammate key, limited to the team space. Never commit .env.\n"
               "GENIFFY_API_KEY=\nGENIFFY_SPACE={space}\nTEAMMEM_AGENT=\nTEAMMEM_PROJECT=\n")


def cli_command() -> str:
    """The command that runs this teammem with this Python, from any folder (quoted for sh)."""
    script = os.path.join(os.path.dirname(sys.executable), "teammem")
    if os.path.isfile(script):  # installed with pip / pipx
        return shlex.quote(script)
    package_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return f"PYTHONPATH={shlex.quote(package_parent)} {shlex.quote(sys.executable)} -m teammem"


def installed_tools() -> List[str]:
    found = []
    for name, (_, command, folders) in TOOLS.items():
        if shutil.which(command) or any(os.path.exists(os.path.expanduser(p)) for p in folders):
            found.append(name)
    return found


def protocol() -> str:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "protocol.md"), encoding="utf-8") as f:
        return f.read().strip() + "\n"


# ── small file helpers ───────────────────────────────────────────────────────────────────────


class InitError(Exception):
    pass


def _read_json(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        return json.loads(text) if text.strip() else {}
    except ValueError as e:
        raise InitError(f"{path} is not valid JSON ({e}); fix it by hand, then run init again. Nothing was changed.")


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def _write_json(path: str, data: Dict[str, Any]) -> None:
    _write(path, json.dumps(data, indent=2) + "\n")


def _changed(path: str, before: Optional[str]) -> bool:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read() != before
    except OSError:
        return before is not None


def _snapshot(path: str) -> Optional[str]:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


# ── init ─────────────────────────────────────────────────────────────────────────────────────


def _mcp(root: str, tool: str) -> None:
    path = os.path.join(root, TOOLS[tool][0])
    if tool == "codex":
        text = _snapshot(path) or ""
        if "[mcp_servers.geniffy]" not in text:
            _write(path, (text.rstrip() + "\n\n" if text.strip() else "") + CODEX_BLOCK)
        return
    data = _read_json(path)
    if tool == "opencode":
        data.setdefault("$schema", "https://opencode.ai/config.json")
        data.setdefault("mcp", {})["geniffy"] = {"type": "remote", "url": MCP_URL, "enabled": True, "oauth": False,
                                                 "headers": {"Authorization": KEY_REF["opencode"]}}
    else:
        server: Dict[str, Any] = {"url": MCP_URL, "headers": {"Authorization": KEY_REF[tool]}}
        if tool == "claude":
            server = {"type": "http", **server}
        data.setdefault("mcpServers", {})["geniffy"] = server
    _write_json(path, data)


def _agents_md(root: str) -> None:
    path = os.path.join(root, "AGENTS.md")
    block = f"{BEGIN}\n{protocol()}{END}\n"
    text = _snapshot(path) or ""
    if BEGIN in text and END in text:
        head, rest = text.split(BEGIN, 1)
        text = head + block + rest.split(END, 1)[1].lstrip("\n")
    else:
        text = (text.rstrip() + "\n\n" if text.strip() else "") + block
    _write(path, text)
    claude_md = os.path.join(root, "CLAUDE.md")
    text = _snapshot(claude_md) or ""
    if "@AGENTS.md" not in text:
        _write(claude_md, (text.rstrip() + "\n\n" if text.strip() else "") + "@AGENTS.md\n")


def _our_hook(command: Any, name: Optional[str] = None) -> bool:
    """A hook command init wrote: `<teammem command> hook <name>`, however the command is quoted."""
    command = str(command or "")
    return "teammem" in command and (command.endswith(f" hook {name}") if name else " hook " in command)


def _hooks(root: str, cli: str) -> None:
    path = os.path.join(root, ".claude", "settings.local.json")
    data = _read_json(path)
    hooks = data.setdefault("hooks", {})
    for event, (name, timeout) in HOOKS.items():
        groups = [g for g in hooks.get(event, [])
                  if not any(_our_hook(h.get("command")) for h in g.get("hooks", []))]
        groups.append({"hooks": [{"type": "command", "command": f"{cli} hook {name}", "timeout": timeout}]})
        hooks[event] = groups
    _write_json(path, data)


def _gitignore(root: str) -> None:
    path = os.path.join(root, ".gitignore")
    text = _snapshot(path) or ""
    have = {line.strip() for line in text.splitlines()}
    missing = [line for line in GITIGNORE if line not in have]
    if missing:
        _write(path, (text.rstrip() + "\n\n" if text.strip() else "") + "# teammem: keys stay out of git\n"
               + "\n".join(missing) + "\n")


def _env(root: str, space: str) -> None:
    example = os.path.join(root, ".env.example")
    if not os.path.exists(example):
        _write(example, ENV_EXAMPLE.format(space=space))
    env = os.path.join(root, ".env")
    if not os.path.exists(env):
        _write(env, ENV_EXAMPLE.format(space=space))
        os.chmod(env, 0o600)


def init(root: str, tools: Optional[List[str]] = None, hooks: bool = True, space: Optional[str] = None) -> List[str]:
    """Connect the project at root. Returns the files that changed."""
    root = os.path.abspath(root)
    tools = tools or list(TOOLS)
    unknown = [t for t in tools if t not in TOOLS]
    if unknown:
        raise InitError(f"unknown tool {', '.join(unknown)}; pick from {', '.join(TOOLS)}")
    files = [TOOLS[t][0] for t in tools] + ["AGENTS.md", "CLAUDE.md", ".gitignore", ".env.example", ".env"]
    if hooks:
        files.append(".claude/settings.local.json")
    for f in files:  # check every JSON file first, so a bad one stops init before anything is written
        if f.endswith(".json"):
            _read_json(os.path.join(root, f))
    before = {f: _snapshot(os.path.join(root, f)) for f in files}
    for t in tools:
        _mcp(root, t)
    _agents_md(root)
    if hooks:
        _hooks(root, cli_command())
    _gitignore(root)
    _env(root, space or memory.team_space())
    return [f for f in files if _changed(os.path.join(root, f), before[f])]


# ── doctor ───────────────────────────────────────────────────────────────────────────────────

OK, WARN, FAIL = "ok", "warn", "fail"
Check = Tuple[str, str]


def check_configs(root: str) -> List[Check]:
    """Each MCP config present: has the geniffy server, reads the key from the environment, holds no key."""
    out: List[Check] = []
    for tool, (rel, _, _) in TOOLS.items():
        path = os.path.join(root, rel)
        text = _snapshot(path)
        if text is None:
            continue
        if "gnf_live_" in text:
            out.append((FAIL, f"{rel} has a key written in it. Remove it, replace it with the environment "
                              "reference (run `teammem init`), and rotate that key."))
        elif tool == "codex":
            good = "[mcp_servers.geniffy]" in text and 'bearer_token_env_var = "GENIFFY_API_KEY"' in text
            out.append((OK, f"{rel}: geniffy, key from $GENIFFY_API_KEY") if good else
                       (FAIL, f"{rel}: no geniffy server reading GENIFFY_API_KEY. Run `teammem init`."))
        else:
            try:
                data = json.loads(text)
            except ValueError:
                out.append((FAIL, f"{rel} is not valid JSON."))
                continue
            servers = (data.get("mcp") if tool == "opencode" else data.get("mcpServers")) if isinstance(data, dict) else None
            server = (servers or {}).get("geniffy") if isinstance(servers or {}, dict) else None
            auth = ((server or {}).get("headers") or {}).get("Authorization")
            if not server:
                out.append((FAIL, f"{rel}: no geniffy server. Run `teammem init`."))
            elif auth != KEY_REF[tool]:
                out.append((FAIL, f"{rel}: the Authorization header should be {KEY_REF[tool]!r} for {tool}, "
                                  f"not {auth!r}. Run `teammem init`."))
            else:
                out.append((OK, f"{rel}: geniffy, key from the environment"))
    if not out:
        out.append((FAIL, "No MCP config for any agent here. Run `teammem init`."))
    return out


def check_files(root: str) -> List[Check]:
    out: List[Check] = []
    agents = _snapshot(os.path.join(root, "AGENTS.md")) or ""
    if BEGIN in agents and END in agents:
        inner = agents.split(BEGIN, 1)[1].split(END, 1)[0].strip()
        out.append((OK, "AGENTS.md has the team memory protocol") if inner == protocol().strip() else
                   (WARN, "AGENTS.md has an older protocol. Run `teammem init` to update it."))
    else:
        out.append((FAIL, "AGENTS.md has no team memory protocol. Run `teammem init`."))
    if "@AGENTS.md" not in (_snapshot(os.path.join(root, "CLAUDE.md")) or ""):
        out.append((WARN, "CLAUDE.md does not import AGENTS.md, so Claude Code won't read the protocol."))
    settings = _read_json_quiet(os.path.join(root, ".claude", "settings.local.json"))
    hooks = settings.get("hooks") or {}
    have = [e for e, (name, _) in HOOKS.items()
            if any(_our_hook(h.get("command"), name) for g in hooks.get(e, []) for h in g.get("hooks", []))]
    if len(have) == len(HOOKS):
        out.append((OK, "Claude Code hooks: briefing at start, matching notes on the first prompt, session saved at end"))
    else:
        out.append((WARN, f"Claude Code hooks missing for {', '.join(e for e in HOOKS if e not in have)}. "
                          "Run `teammem init`."))
    if os.path.exists(os.path.join(root, ".env")):
        ignored = _git_ignored(root, ".env")
        if ignored is False:
            out.append((FAIL, ".env is not git-ignored, so the key could be committed. Run `teammem init`."))
        elif ignored:
            out.append((OK, ".env is git-ignored"))
    return out


def _read_json_quiet(path: str) -> Dict[str, Any]:
    try:
        return _read_json(path)
    except InitError:
        return {}


def _git_ignored(root: str, rel: str) -> Optional[bool]:
    try:
        r = subprocess.run(["git", "check-ignore", "-q", rel], cwd=root, capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return {0: True, 1: False}.get(r.returncode)  # 128: not a git repo


def mcp_handshake(key: str, timeout: float = 15) -> Tuple[int, str]:
    """What an agent's MCP client sees when it connects with this key: (HTTP status, message)."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {},
        "clientInfo": {"name": "teammem-doctor", "version": "0.2"}}}).encode()
    req = urllib.request.Request(MCP_URL, data=body, method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, "connected"
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8", "replace")).get("error", {}).get("message", "")
        except ValueError:
            msg = ""
        return e.code, msg[:200]
    except (urllib.error.URLError, OSError) as e:
        return 0, str(e)


def check_key(exported: bool) -> List[Check]:
    out: List[Check] = []
    key = os.environ.get("GENIFFY_API_KEY", "")
    if not key:
        return [(FAIL, "No GENIFFY_API_KEY in the environment or .env. Ask your team admin for a teammate key "
                       "(`teammem keys create --name <you>`) and put it in .env.")]
    if not exported:
        out.append((WARN, "GENIFFY_API_KEY is only in .env. MCP configs read the environment, so start your agent "
                          "from a shell that ran `set -a; source .env; set +a`. (The Claude Code hooks read .env "
                          "themselves and still work.)"))
    else:
        out.append((OK, "GENIFFY_API_KEY is exported, so MCP configs can read it"))
    space = memory.team_space()
    try:
        me = memory._geniffy().me()
        info = me if isinstance(me, dict) else getattr(me, "__dict__", {})
        if info.get("limited"):
            if info.get("space") == space:
                out.append((OK, f"key is a teammate key limited to {space}"))
            else:
                out.append((FAIL, f"key is limited to {info.get('space')}, but GENIFFY_SPACE is {space}. "
                                  f"Set GENIFFY_SPACE={info.get('space')} in .env."))
        else:
            out.append((WARN, "this is a whole-account key. Over MCP, an agent that doesn't name the space writes "
                              "to your personal memory, not the team's. Give each agent a teammate key "
                              "(`teammem keys create`)."))
    except Exception as e:
        out.append((FAIL, f"Geniffy refused the key: {getattr(e, 'message', e)}"))
        return out
    status, msg = mcp_handshake(key)
    out.append((OK, "MCP endpoint accepts the key") if status == 200 else
               (FAIL, f"MCP endpoint answered {status}: {msg}"))
    try:
        brief = memory.recall(None, "doctor: what does the team know about this project?")
        out.append((OK, f"briefing works ({'empty space so far' if brief.startswith(memory.NOTHING_YET) else f'{len(brief)} chars'})"))
    except Exception as e:
        out.append((FAIL, f"briefing failed: {e}"))
    return out


def last_hook_failure() -> List[Check]:
    from .hooks import _state_dir

    try:
        with open(os.path.join(_state_dir(), "hooks.log"), encoding="utf-8") as f:
            lines = f.readlines()[-50:]
    except OSError:
        return []
    failed = [line.strip() for line in lines if "FAILED" in line]
    return [(WARN, f"last hook failure: {failed[-1]}")] if failed else []


def doctor(root: str, exported: bool) -> List[Check]:
    root = os.path.abspath(root)
    tools = installed_tools()
    checks: List[Check] = [(OK if tools else WARN, f"agents installed: {', '.join(tools) or 'none found'}")]
    return checks + check_configs(root) + check_files(root) + check_key(exported) + last_hook_failure()
