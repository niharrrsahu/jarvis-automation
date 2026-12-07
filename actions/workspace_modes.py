"""
Workspace modes — one sentence sets up the whole laptop for what you are about to do (Nihar Sahu).
Idea from Ultron's "Workspace Matrix"; written fresh for JARVIS.

  "Jarvis, coding mode"   -> VS Code, GitHub, Claude; Best performance power plan
  "Jarvis, gaming mode"   -> Best performance, closes heavy background apps (after a HUD CONFIRM), Steam/Epic
  "Jarvis, study mode"    -> focus: closes distractions (after CONFIRM), notes + YouTube study playlist search
  "Jarvis, trading mode"  -> AI Trading Desk, TradingView, Upstox
  "Jarvis, chill mode"    -> Spotify / YouTube, balanced power plan

Edit or add modes in config/workspace_modes.json (created on first use). Nothing is closed without your CONFIRM.
"""
from __future__ import annotations

import json
import subprocess
import webbrowser
from pathlib import Path

CFG = Path(__file__).resolve().parent.parent / "config" / "workspace_modes.json"

# Windows power plans (built-in GUIDs)
POWER = {"best": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c", "balanced": "381b4222-f694-41f0-9685-ff5bb260df2e",
         "saver": "a1841308-3542-4db1-8c4e-3b98e5e7d2b0"}

DEFAULT = {
    "coding": {"say": "Coding mode on. VS Code is opening, performance is at maximum.",
               "apps": ["Visual Studio Code"], "urls": ["https://github.com/niharrrsahu", "https://claude.ai"],
               "power": "best", "close": []},
    "gaming": {"say": "Gaming mode on. Maximum performance.",
               "apps": ["Steam"], "urls": [], "power": "best",
               "close": ["OneDrive.exe", "Teams.exe", "ms-teams.exe", "Code.exe", "GitHubDesktop.exe", "Antigravity.exe"]},
    "study": {"say": "Study mode on. Distractions are closed. Focus, sir.",
              "apps": ["Notepad"], "urls": ["https://www.youtube.com/results?search_query=lofi+study+music"],
              "power": "balanced", "close": ["WhatsApp.exe", "Telegram.exe", "Discord.exe", "steam.exe"]},
    "trading": {"say": "Trading mode on. The desk is opening.",
                "apps": [], "urls": ["http://127.0.0.1:8600", "https://in.tradingview.com/chart/", "https://pro.upstox.com"],
                "power": "best", "close": []},
    "chill": {"say": "Chill mode on. Enjoy, sir.",
              "apps": ["Spotify"], "urls": [], "power": "balanced", "close": []},
}


def _modes() -> dict:
    if not CFG.exists():
        CFG.parent.mkdir(parents=True, exist_ok=True)
        CFG.write_text(json.dumps(DEFAULT, indent=2), encoding="utf-8")
    try:
        return {**DEFAULT, **json.loads(CFG.read_text(encoding="utf-8"))}
    except Exception:
        return DEFAULT


def _power(plan: str) -> str:
    from core.platform_utils import set_power      # powercfg | pmset | powerprofilesctl
    if not plan:
        return ""
    return f"power plan: {plan}" if set_power({"best": "performance"}.get(plan, plan)) else ""


def _running(names: list[str]) -> list[str]:
    import psutil
    want = {n.lower().removesuffix(".exe") for n in names}      # "Code.exe" also matches "code" on Linux / macOS
    found = set()
    for p in psutil.process_iter(["name"]):
        n = (p.info["name"] or "")
        if n.lower().removesuffix(".exe") in want:
            found.add(n)
    return sorted(found)


def _close(names: list[str]) -> str:
    import psutil
    want = {n.lower().removesuffix(".exe") for n in names}
    c = 0
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower().removesuffix(".exe") in want:
                p.terminate()
                c += 1
        except Exception:
            pass
    return f"Closed {', '.join(names)}." if c else "Nothing to close."


def workspace_modes(parameters: dict, player=None) -> str:
    modes = _modes()
    mode = str(parameters.get("mode") or "").lower().replace(" mode", "").strip()
    if mode in ("", "list", "help"):
        return "Modes: " + ", ".join(modes) + ". Edit them in config/workspace_modes.json."
    m = modes.get(mode)
    if not m:
        return f"I don't have a '{mode}' mode. I have: {', '.join(modes)}."
    done = []
    try:
        from actions.open_app import open_app
        for a in m.get("apps", []):
            r = open_app({"app_name": a}, player=player)
            done.append(r)
    except Exception as e:
        done.append(f"apps failed: {e}")
    for u in m.get("urls", []):
        try:
            webbrowser.open(u)
        except Exception:
            pass
    p = _power(m.get("power", ""))
    if p:
        done.append(p)
    say = m.get("say") or f"{mode.title()} mode on."
    running = _running(m.get("close", []))
    if running:
        from core import confirm
        ask = confirm.request(key=f"mode_{mode}", title=f"{mode.title()} mode: close {len(running)} apps?",
                              detail="Will close: " + ", ".join(running) + ". Save your work in them first.",
                              run=lambda: _close(running))
        return f"{say} ({'; '.join(done)}) {ask}"
    return f"{say} ({'; '.join(done)})"


TOOL = {
    "name": "workspace_modes",
    "description": ("Set up the laptop for an activity in one go: coding, gaming, study, trading or chill mode (opens the "
                    "right apps and sites, sets the power plan, offers to close distractions with an on-screen confirm). "
                    "Use when the user says 'coding mode', 'gaming mode', 'padhai mode', 'trading mode', 'chill mode'."),
    "parameters": {
        "type": "OBJECT",
        "properties": {"mode": {"type": "STRING", "description": "coding | gaming | study | trading | chill | list"}},
        "required": ["mode"],
    },
    "handler": workspace_modes,
}
