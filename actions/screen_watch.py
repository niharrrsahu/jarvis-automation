"""
Screen Watch — JARVIS keeps looking at your screen continuously, so "ye error kya hai?", "is chart pe kya dikh raha
hai?" or "isko fix karo" work without asking him to take a screenshot first (Nihar Sahu).

  * "Jarvis, screen dekhte raho" / "screen watch on"   -> live screen frames go to the Gemini Live session
  * "screen watch off" / "screen mat dekho"             -> stops immediately
  * Frames are sent only when the screen actually changed (cheap on tokens), at most one every `interval` seconds,
    and only while JARVIS is awake (mode "awake"), or all the time (mode "always", slower: one every 15 s+).
  * Privacy: it pauses by itself while a password manager, banking, payment, OTP or login window is in front, and
    nothing is ever saved to disk. A red "SCREEN WATCH" note shows on the HUD while it is on.
  * Off by default after a restart unless you said "always on" (memory/screen_watch.json).
"""
from __future__ import annotations

import hashlib
import io
import json
import time
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "memory" / "screen_watch.json"

SENSITIVE = ("password", "passwort", "bitwarden", "1password", "keepass", "lastpass", "dashlane", "credential",
             "sign in", "signin", "log in", "login", "otp", "one-time", "verification code", "2fa", "authenticator",
             "bank", "netbanking", "upi", "paytm", "phonepe", "google pay", "gpay", "razorpay", "checkout", "payment",
             "card number", "cvv", "aadhaar", "pan card", "incognito", "inprivate", "private browsing")

_st = {"on": False, "mode": "awake", "interval": 3.0, "persist": False, "last_hash": None, "last_sent": 0.0,
       "sent": 0, "paused_reason": ""}


def _load() -> None:
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
        if d.get("persist"):
            _st.update(on=bool(d.get("on")), mode=d.get("mode", "awake"), interval=float(d.get("interval", 3)),
                       persist=True)
    except Exception:
        pass


def _save() -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps({k: _st[k] for k in ("on", "mode", "interval", "persist")}), encoding="utf-8")


_load()


def front_title() -> str:
    """Title + app name of the window in front (Windows, macOS, Linux X11 / Hyprland / Sway)."""
    from core.platform_utils import front_window
    title, app = front_window()
    return f"{title} {app}".strip()


def sensitive(title: str) -> bool:
    t = title.lower()
    return any(w in t for w in SENSITIVE)


def enabled() -> bool:
    return _st["on"]


def due(awake: bool) -> bool:
    """main.py asks this every second; True = grab a frame now."""
    if not _st["on"]:
        return False
    if _st["mode"] != "always" and not awake:
        return False
    gap = _st["interval"] if awake else max(15.0, _st["interval"])
    return time.time() - _st["last_sent"] >= gap


def grab() -> tuple[bytes, str] | None:
    """A compressed JPEG of the main screen, or None when nothing changed or a sensitive window is in front."""
    title = front_title()
    if sensitive(title):
        _st["paused_reason"] = "sensitive window in front"
        _st["last_sent"] = time.time()
        return None
    _st["paused_reason"] = ""
    img = _shot()
    if img is None:
        return None
    small = img.resize((64, 36)).convert("L")
    h = hashlib.md5(bytes(v // 16 for v in small.tobytes())).hexdigest()     # ignores tiny flicker (cursor, clock)
    _st["last_sent"] = time.time()
    if h == _st["last_hash"]:
        return None
    _st["last_hash"] = h
    img.thumbnail((1280, 800))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=70)
    _st["sent"] += 1
    return buf.getvalue(), "image/jpeg"


def _shot():
    """Main screen as a PIL image: mss (Windows, macOS, Linux X11), else grim / spectacle / gnome-screenshot (Wayland)."""
    import PIL.Image
    try:
        import mss
        with mss.mss() as sct:
            mons = sct.monitors
            shot = sct.grab(mons[1] if len(mons) > 1 else mons[0])
            return PIL.Image.frombytes("RGB", shot.size, shot.rgb)
    except Exception as e:
        err = e
    import shutil, subprocess, tempfile, os
    tmp = os.path.join(tempfile.gettempdir(), "jarvis_screen_watch.png")
    for cmd in (["grim", tmp], ["spectacle", "-b", "-n", "-f", "-o", tmp], ["gnome-screenshot", "-f", tmp]):
        if shutil.which(cmd[0]):
            try:
                if subprocess.run(cmd, capture_output=True, timeout=8).returncode == 0 and os.path.exists(tmp):
                    img = PIL.Image.open(tmp).convert("RGB")
                    os.remove(tmp)                       # nothing stays on disk
                    return img
            except Exception:
                pass
    if not _st.get("warned"):
        _st["warned"] = True
        print(f"[ScreenWatch] cannot capture the screen here ({err}); install grim (Wayland) or allow screen recording")
    return None


def screen_watch(parameters: dict, player=None) -> str:
    p = parameters or {}
    action = str(p.get("action") or "status").lower()
    if action in ("on", "start", "enable"):
        _st["on"] = True
        if p.get("mode") in ("awake", "always"):
            _st["mode"] = p["mode"]
        if p.get("interval"):
            _st["interval"] = min(30.0, max(1.0, float(p["interval"])))
        if p.get("remember") is not None:
            _st["persist"] = bool(p["remember"])
        _st["last_hash"] = None
        _save()
        if player is not None:
            try:
                player.show_content("SCREEN WATCH — ON",
                                    "JARVIS is looking at your screen (only frames that changed; nothing is saved).\n"
                                    "Pauses by itself on password, bank, payment, OTP and login windows.\n"
                                    "Say 'screen watch off' to stop.")
            except Exception:
                pass
        return (f"Screen watch is on ({_st['mode']} mode, a frame at most every {_st['interval']:g} s when the screen "
                "changes). Tell the user you can now see their screen live; answer screen questions from the frames "
                "you receive instead of calling screen_process.")
    if action in ("off", "stop", "disable"):
        _st["on"] = False
        _save()
        return "Screen watch is off. You no longer receive screen frames."
    return (f"Screen watch is {'on' if _st['on'] else 'off'}; mode {_st['mode']}; interval {_st['interval']:g} s; "
            f"{_st['sent']} frames sent this run" + (f"; paused: {_st['paused_reason']}" if _st["paused_reason"] else "")
            + ".")


TOOL = {
    "name": "screen_watch",
    "description": (
        "Continuous screen monitoring: JARVIS keeps seeing the user's screen as live frames (only when it changes; "
        "pauses on password/bank/payment/OTP/login windows; nothing saved). action: on (mode 'awake' = while you "
        "are talking to JARVIS, 'always' = also in the background every 15 s+; interval seconds 1-30, default 3; "
        "remember true = stay on after restart) | off | status. Use for 'screen dekhte raho', 'meri screen pe nazar "
        "rakho', 'screen watch on/off'. While it is on, answer questions about the screen from the frames instead "
        "of calling screen_process."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "on | off | status"},
            "mode": {"type": "STRING", "description": "awake (default) | always"},
            "interval": {"type": "NUMBER", "description": "Seconds between frames, 1-30 (default 3)"},
            "remember": {"type": "BOOLEAN", "description": "Keep it on after JARVIS restarts"},
        },
        "required": ["action"],
    },
    "handler": screen_watch,
}
