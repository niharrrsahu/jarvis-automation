"""
JARVIS as an MCP server (Nihar Sahu) — Claude Desktop, Claude Code or any MCP app can use JARVIS's skills.

Add to Claude Code:     claude mcp add jarvis -- python C:/Users/<you>/Documents/AUTOMATION/jarvis_mcp_server.py
Add to Claude Desktop:  "jarvis": {"command": "python", "args": ["C:/Users/<you>/Documents/AUTOMATION/jarvis_mcp_server.py"]}

Tools: web_agent (multi-step job in JARVIS's Chrome), trading_desk (the AI Trading Desk app), web_search,
and mcp_status. Runs over stdio on this computer only. The same safety rules hold: the web agent never types
passwords / codes and refuses (instead of clicking) anything that pays, sends, posts or deletes, because there is
no HUD here to press CONFIRM on.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import builtins  # noqa: E402

_print = builtins.print
# stdout is the MCP channel: every print from JARVIS's skills goes to stderr instead
builtins.print = lambda *a, **k: _print(*a, **{**k, "file": k.get("file") or sys.stderr})

try:                                                    # mcp 2.x
    from mcp.server.mcpserver import MCPServer as _Server  # noqa: E402
except ImportError:                                     # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server  # noqa: E402

mcp = _Server("jarvis", instructions=(
    "JARVIS by Nihar Sahu: a desktop assistant on the user's Windows laptop. web_agent does multi-step jobs in a real "
    "Chrome window (research, compare, read dashboards, fill forms; never passwords; never pays/sends/posts). "
    "trading_desk reads the user's AI Trading Desk app (real market data, paper trading only)."))


class _Silent:
    """Stands in for the HUD: collects what JARVIS would have shown."""
    def __init__(self):
        self.lines: list[str] = []

    def write_log(self, t):
        self.lines.append(str(t))

    def show_content(self, title, text):
        self.lines.append(f"{title}\n{text}")


@mcp.tool()
def web_agent(goal: str, start_url: str = "", timeout_minutes: int = 8) -> str:
    """Do a multi-step job on websites in JARVIS's Chrome window and return the result.
    goal: everything to achieve, with all details. start_url: optional first page."""
    from actions import web_agent as wa
    said: list[str] = []
    ui = _Silent()
    msg = wa.web_agent({"goal": goal, "start_url": start_url}, player=ui, speak=said.append)
    run = wa._RUN
    if run and run.thread:
        run.thread.join(max(1, min(timeout_minutes, 20)) * 60)
        if run.thread.is_alive():
            run.stop.set()
            return "Stopped: the job took longer than the time limit. Steps: " + " | ".join(run.history[-8:])
    report = said[-1] if said else msg
    report = report.split("Result: ", 1)[-1].split(" — Tell the user", 1)[0]
    steps = " | ".join(run.history[-10:]) if run else ""
    return f"{report}\n\nSteps: {steps}"


@mcp.tool()
def trading_desk(action: str = "analyze", symbol: str = "", market: str = "india") -> str:
    """The AI Trading Desk app (real data, paper trading, never orders).
    action: analyze | quote | scan | market | open. symbol: e.g. Reliance, TCS.NS, NIFTY, AAPL. market: india | us."""
    from actions.trading_desk import trading_desk as td
    return td({"action": action, "symbol": symbol, "market": market})


@mcp.tool()
def web_search(query: str, mode: str = "search") -> str:
    """JARVIS web search. mode: search | news | research | price | compare."""
    from actions.web_search import web_search as ws
    return ws({"query": query, "mode": mode}, player=_Silent())


@mcp.tool()
def mcp_status() -> str:
    """Which MCP servers JARVIS itself is connected to."""
    from core.mcp_hub import McpHub
    hub = McpHub(logger=lambda m: None).start()
    hub.wait_ready(60)
    s = hub.status()
    hub.close()
    return s


if __name__ == "__main__":
    mcp.run()
