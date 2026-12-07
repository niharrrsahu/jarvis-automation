"""
MCP hub — JARVIS uses any MCP server, the same way Claude Desktop / Claude Code do (Nihar Sahu).

List servers in config/mcp_servers.json (same shape as Claude's config, so you can copy entries across):

    {
      "mcpServers": {
        "filesystem": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:/Users/me/Documents"]},
        "github":     {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-github"],
                       "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": "..."}},
        "remote-one": {"url": "https://example.com/mcp", "headers": {"Authorization": "Bearer ..."}},
        "risky-one":  {"command": "...", "confirm": "all"}
      }
    }

Every tool of every server becomes a JARVIS skill named mcp_<server>_<tool> — usable by voice, from the phone,
and from the Ctrl+K palette. Servers run on a background event loop; a server that fails to start is logged
and skipped, never blocking JARVIS.

Safety: a tool the server marks destructive (MCP annotation destructiveHint), or any tool of a server with
"confirm": "all", waits for the CONFIRM button on the HUD before it runs (core.confirm — the model cannot press it).
Tools listed in "disabled": [...] are hidden. The config file can hold tokens: it is git-ignored.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import threading
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Callable

_NAME_OK = re.compile(r"[^a-zA-Z0-9_]")
_TYPES = {"object": "OBJECT", "string": "STRING", "number": "NUMBER", "integer": "INTEGER",
          "boolean": "BOOLEAN", "array": "ARRAY"}


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


CONFIG = _base_dir() / "config" / "mcp_servers.json"


def to_gemini_schema(s: dict | None, depth: int = 0) -> dict:
    """JSON Schema (what MCP servers publish) -> the subset Gemini function declarations accept."""
    if not isinstance(s, dict) or depth > 6:
        return {"type": "STRING"}
    for alt in ("anyOf", "oneOf"):
        if isinstance(s.get(alt), list):
            pick = next((x for x in s[alt] if isinstance(x, dict) and x.get("type") not in (None, "null")), None)
            if pick:
                merged = {**pick, "description": s.get("description") or pick.get("description")}
                return to_gemini_schema(merged, depth + 1)
    t = s.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), "string")
    g = {"type": _TYPES.get(t or ("object" if "properties" in s else "string"), "STRING")}
    if s.get("description"):
        g["description"] = str(s["description"])[:600]
    if isinstance(s.get("enum"), list) and g["type"] == "STRING":
        g["enum"] = [str(x) for x in s["enum"]][:50]
    if g["type"] == "OBJECT":
        props = s.get("properties") or {}
        g["properties"] = {k: to_gemini_schema(v, depth + 1) for k, v in list(props.items())[:40]}
        req = [r for r in (s.get("required") or []) if r in g["properties"]]
        if req:
            g["required"] = req
        if not g["properties"]:
            g.pop("properties")
    if g["type"] == "ARRAY":
        g["items"] = to_gemini_schema(s.get("items") or {"type": "string"}, depth + 1)
    return g


def tool_name(server: str, tool: str) -> str:
    n = _NAME_OK.sub("_", f"mcp_{server}_{tool}")
    return n[:64]


def _attr(o, *names):
    """mcp 2.x uses snake_case field names, 1.x camelCase: read whichever exists."""
    for n in names:
        try:
            v = getattr(o, n)
        except AttributeError:
            continue
        return v
    return None


def _text_of(result) -> str:
    parts = []
    for c in getattr(result, "content", None) or []:
        if getattr(c, "type", "") == "text":
            parts.append(c.text)
        elif getattr(c, "type", "") == "image":
            parts.append("[image returned]")
        elif getattr(c, "type", "") == "resource":
            r = getattr(c, "resource", None)
            parts.append(getattr(r, "text", None) or f"[resource {getattr(r, 'uri', '')}]")
    sc = _attr(result, "structured_content", "structuredContent")
    if not parts and sc:
        parts.append(json.dumps(sc, ensure_ascii=False)[:4000])
    out = "\n".join(parts).strip() or "Done."
    if _attr(result, "is_error", "isError"):
        out = "The tool reported an error: " + out
    return out[:8000]


class McpHub:
    def __init__(self, logger: Callable[[str], None] = print):
        self.log = logger
        self.loop = asyncio.new_event_loop()
        self.ready = threading.Event()
        self.servers: dict[str, dict] = {}          # name -> {"session", "status", "tools": [...]}
        self.tools: dict[str, tuple[str, str, dict, bool]] = {}   # jarvis name -> (server, tool, decl, needs_confirm)
        self._tasks: list = []
        self._stop: asyncio.Event | None = None
        self._thread = threading.Thread(target=self._run, daemon=True, name="mcp-hub")

    # ── lifecycle ────────────────────────────────────────────────────────────
    def start(self) -> "McpHub":
        self._thread.start()
        return self

    def _run(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._connect_all())
        self.ready.set()
        self.loop.run_forever()

    def _config(self) -> dict:
        if not CONFIG.exists():
            return {}
        try:
            return (json.loads(CONFIG.read_text(encoding="utf-8")) or {}).get("mcpServers") or {}
        except Exception as e:
            self.log(f"MCP: config/mcp_servers.json is not valid JSON ({e}).")
            return {}

    async def _connect_all(self):
        self._stop = asyncio.Event()
        cfg = self._config()
        if not cfg:
            return
        evs = []
        for n, c in cfg.items():
            if isinstance(c, dict) and not c.get("disabled_server"):
                ev = asyncio.Event()
                evs.append(ev)
                self._tasks.append(asyncio.create_task(self._serve(n, c, ev)))
        await asyncio.wait([asyncio.create_task(e.wait()) for e in evs], timeout=60)
        self.log(f"MCP: {sum(s['status'] == 'ready' for s in self.servers.values())} of {len(cfg)} servers ready, "
                 f"{len(self.tools)} tools.")

    async def _serve(self, name: str, c: dict, ready: asyncio.Event):
        """One long-lived task per server: the connection is opened and closed in the same task (anyio needs that)."""
        from mcp import ClientSession
        st = self.servers[name] = {"status": "starting", "tools": [], "session": None, "error": ""}
        try:
          async with AsyncExitStack() as stack:
            if c.get("url"):
                import mcp.client.streamable_http as sh
                if hasattr(sh, "streamable_http_client"):                       # mcp 2.x
                    hc = None
                    if c.get("headers"):
                        try:
                            import httpx2 as _hx
                        except ImportError:
                            import httpx as _hx
                        hc = await stack.enter_async_context(_hx.AsyncClient(headers=c["headers"], timeout=60))
                    ctx = sh.streamable_http_client(c["url"], http_client=hc) if hc else sh.streamable_http_client(c["url"])
                else:                                                              # mcp 1.x
                    ctx = sh.streamablehttp_client(c["url"], headers=c.get("headers") or None)
                got = await stack.enter_async_context(ctx)
                r, w = got[0], got[1]
            else:
                from mcp.client.stdio import StdioServerParameters, stdio_client
                cmd = c["command"]
                args = [str(a) for a in c.get("args") or []]
                if os.name == "nt" and cmd in ("npx", "npm", "node") and not cmd.endswith(".cmd"):
                    cmd = cmd + ".cmd" if cmd != "node" else cmd
                p = StdioServerParameters(command=cmd, args=args, env={**os.environ, **(c.get("env") or {})},
                                          cwd=c.get("cwd") or None)
                r, w = await stack.enter_async_context(stdio_client(p))
            sess = await stack.enter_async_context(ClientSession(r, w))
            await asyncio.wait_for(sess.initialize(), timeout=45)
            listed = await asyncio.wait_for(sess.list_tools(), timeout=30)
            off = set(c.get("disabled") or [])
            confirm_all = str(c.get("confirm") or "").lower() == "all"
            for t in listed.tools:
                if t.name in off:
                    continue
                ann = getattr(t, "annotations", None)
                destructive = bool(ann and _attr(ann, "destructive_hint", "destructiveHint"))
                jn = tool_name(name, t.name)
                decl = {"name": jn,
                        "description": f"[MCP {name}] {(t.description or t.name)[:900]}",
                        "parameters": to_gemini_schema(_attr(t, "input_schema", "inputSchema") or {"type": "object"})}
                if decl["parameters"].get("type") != "OBJECT":
                    decl["parameters"] = {"type": "OBJECT", "properties": {}}
                decl["parameters"].setdefault("properties", {})
                self.tools[jn] = (name, t.name, decl, confirm_all or destructive)
                st["tools"].append(t.name)
            st.update(status="ready", session=sess)
            self.log(f"MCP: {name} ready ({len(st['tools'])} tools).")
            ready.set()
            await self._stop.wait()
        except BaseException as e:                                   # noqa: BLE001 — log, never crash JARVIS
            def _leaf(x):
                while hasattr(x, "exceptions") and x.exceptions:
                    x = x.exceptions[0]
                return x
            leaf = _leaf(e)
            msg = f"{type(leaf).__name__}: {leaf}" if str(leaf) else type(leaf).__name__
            if os.environ.get("JARVIS_MCP_DEBUG"):
                import traceback
                traceback.print_exception(leaf)
            st.update(status="failed", error=msg[:200], session=None)
            for k in [k for k, v in self.tools.items() if v[0] == name]:
                self.tools.pop(k, None)
            self.log(f"MCP: {name} failed — {msg[:160]}")
        finally:
            ready.set()

    # ── used by main.py ──────────────────────────────────────────────────────
    def wait_ready(self, timeout: float = 10.0) -> None:
        self.ready.wait(timeout)

    def declarations(self) -> list[dict]:
        return [v[2] for v in self.tools.values()]

    def has(self, name: str) -> bool:
        return name in self.tools

    def status(self) -> str:
        if not self.servers:
            return "No MCP servers configured (config/mcp_servers.json)."
        return "; ".join(f"{n}: {s['status']}" + (f" ({len(s['tools'])} tools)" if s["tools"] else "")
                         + (f" — {s['error']}" if s["error"] else "") for n, s in self.servers.items())

    def _call(self, name: str, args: dict, timeout: float) -> str:
        server, tool, _, _ = self.tools[name]
        sess = self.servers[server]["session"]
        if sess is None:
            return f"The MCP server {server} is not connected."
        fut = asyncio.run_coroutine_threadsafe(sess.call_tool(tool, args or {}), self.loop)
        return _text_of(fut.result(timeout=timeout))

    def call(self, name: str, args: dict, timeout: float = 120.0) -> str:
        if name not in self.tools:
            return f"MCP tool {name} is not available."
        server, tool, _, needs_confirm = self.tools[name]
        if needs_confirm:
            from core import confirm
            if confirm.pending_title():
                return "Another confirmation is already waiting on the HUD. Ask the user to answer it first."
            shown = json.dumps(args, ensure_ascii=False)[:160]
            return confirm.request(key=f"mcp-{name}", title=f"{server}: {tool}", detail=f"Arguments: {shown}",
                                   run=lambda: self._call(name, args, timeout))
        return self._call(name, args, timeout)

    def close(self):
        async def _close():
            if self._stop:
                self._stop.set()
            await asyncio.gather(*self._tasks, return_exceptions=True)
        try:
            asyncio.run_coroutine_threadsafe(_close(), self.loop).result(timeout=10)
        except Exception:
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)
