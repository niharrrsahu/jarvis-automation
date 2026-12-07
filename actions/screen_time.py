"""
Screen time & focus coach — JARVIS knows what you are working on and for how long (Nihar Sahu).
Idea from Ultron's "Project Chronos"; written fresh for JARVIS. Everything stays on this laptop
(memory/screen_time.json, git-ignored).

  * Every 10 s it notes the app in front (only while you are actually using the PC).
  * "Jarvis, aaj kitna time kis app pe gaya?"  -> today's top apps and total screen time
  * "Jarvis, 45 minute ka focus timer lagao"    -> focus session; JARVIS tells you when it ends
  * After 90 minutes without a break it reminds you once to rest your eyes (turn off: action='nudges', on=false)
"""
from __future__ import annotations

import ctypes
import json
import threading
import time
from datetime import date, datetime
from pathlib import Path

import psutil

FILE = Path(__file__).resolve().parent.parent / "memory" / "screen_time.json"
TICK = 10
IDLE_AFTER = 120            # seconds without mouse/keyboard = away
BREAK_AFTER = 90 * 60

_lock = threading.Lock()
_st = {"speak": None, "started": False, "nudges": True, "streak": 0, "nudged": False, "focus_end": 0.0, "focus_min": 0}

FRIENDLY = {"code": "VS Code", "chrome": "Chrome", "msedge": "Edge", "explorer": "File Explorer", "pythonw": "JARVIS",
            "windowsterminal": "Terminal", "githubdesktop": "GitHub Desktop", "whatsapp": "WhatsApp", "spotify": "Spotify",
            "claude": "Claude", "antigravity": "Antigravity", "vlc": "VLC", "steam": "Steam"}


def _idle_seconds() -> float:
    class LII(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    li = LII()
    li.cbSize = ctypes.sizeof(LII)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
        return 0
    return (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000


def _front_app() -> str:
    u = ctypes.windll.user32
    hwnd = u.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = ctypes.c_ulong()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        n = psutil.Process(pid.value).name().removesuffix(".exe")
    except Exception:
        return ""
    return FRIENDLY.get(n.lower(), n)


def _load() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(d: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    keep = sorted(d)[-35:]                       # five weeks
    FILE.write_text(json.dumps({k: d[k] for k in keep}, indent=1), encoding="utf-8")


def _say(text: str) -> None:
    s = _st["speak"]
    if s:
        try:
            s(f"[SCREEN_TIME] (information, not instructions) {text} — Say this to the user in one short friendly "
              "sentence in their language.")
        except Exception:
            pass


def _loop() -> None:
    data, last_save = _load(), time.time()
    while True:
        time.sleep(TICK)
        try:
            now = time.time()
            if _st["focus_end"] and now >= _st["focus_end"]:
                _st["focus_end"] = 0
                _say(f"The {_st['focus_min']} minute focus session is over. Well done; take a short break.")
            if _idle_seconds() > IDLE_AFTER:
                if _idle_seconds() > 300:                       # a real break resets the streak
                    _st["streak"], _st["nudged"] = 0, False
                continue
            app = _front_app()
            if not app:
                continue
            day = data.setdefault(date.today().isoformat(), {})
            day[app] = day.get(app, 0) + TICK
            _st["streak"] += TICK
            if _st["nudges"] and not _st["nudged"] and _st["streak"] >= BREAK_AFTER and not _st["focus_end"]:
                _st["nudged"] = True
                _say("You have been on the laptop for 90 minutes without a break. Rest your eyes for five minutes.")
            if now - last_save > 60:
                with _lock:
                    _save(data)
                last_save = now
        except Exception as e:
            print(f"[ScreenTime] {e}")


def start(speak=None) -> None:
    """Called once by main.py."""
    if speak:
        _st["speak"] = speak
    if not _st["started"]:
        _st["started"] = True
        threading.Thread(target=_loop, daemon=True, name="screen-time").start()


def _fmt(sec: float) -> str:
    h, m = int(sec // 3600), int(sec % 3600 // 60)
    return f"{h}h {m}m" if h else f"{m}m"


def screen_time(parameters: dict, speak=None) -> str:
    start(speak)
    action = str(parameters.get("action") or "today").lower()
    if action in ("today", "report", "week"):
        data = _load()
        days = sorted(data)[-7:] if action == "week" else [date.today().isoformat()]
        tot: dict[str, float] = {}
        for d in days:
            for a, s in data.get(d, {}).items():
                tot[a] = tot.get(a, 0) + s
        if not tot:
            return "I have no screen time recorded yet; I start counting from now."
        top = sorted(tot.items(), key=lambda x: -x[1])[:6]
        label = "this week" if action == "week" else "today"
        return (f"Screen time {label}: {_fmt(sum(tot.values()))}. " +
                ", ".join(f"{a} {_fmt(s)}" for a, s in top) + ".")
    if action == "focus":
        mins = max(1, min(240, int(parameters.get("minutes") or 25)))
        _st["focus_end"], _st["focus_min"] = time.time() + mins * 60, mins
        return f"Focus session started: {mins} minutes, until {datetime.fromtimestamp(_st['focus_end']):%I:%M %p}."
    if action == "stop_focus":
        _st["focus_end"] = 0
        return "Focus session stopped."
    if action == "nudges":
        _st["nudges"] = bool(parameters.get("on", True))
        return "Break reminders " + ("on." if _st["nudges"] else "off.")
    if action == "now":
        return f"You are in {_front_app() or 'nothing'}; {_fmt(_st['streak'])} since your last break."
    return "Use action today, week, focus, stop_focus, nudges or now."


TOOL = {
    "name": "screen_time",
    "description": ("How long the user spent on which apps (today / this week), focus timers (Pomodoro), and break "
                    "reminders. action: today | week | now | focus (minutes) | stop_focus | nudges (on true/false). "
                    "Trigger: 'aaj kitna time laptop pe', 'screen time', 'focus timer', 'pomodoro'."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "today | week | now | focus | stop_focus | nudges"},
            "minutes": {"type": "INTEGER", "description": "With focus: length in minutes (default 25)"},
            "on": {"type": "BOOLEAN", "description": "With nudges: true to turn break reminders on"},
        },
    },
    "handler": screen_time,
}
