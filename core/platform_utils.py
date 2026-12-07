"""
One place for the few things that differ between Windows, macOS and Linux (and other Unix desktops).

Every function here works on all three and fails soft: when a tool is missing it returns an empty value instead of
raising, so a JARVIS feature degrades instead of crashing.

  front_window()      -> (window title, app name)       Windows API | osascript | xdotool / hyprctl / swaymsg
  idle_seconds()      -> seconds since last key/mouse   Windows API | ioreg     | xprintidle
  media_key(name)     -> play / next / prev / vol_up / vol_down / mute
                         Windows keybd_event | osascript (volume) + pynput | playerctl + pactl/wpctl (+ pynput)
  set_power(plan)     -> "performance" / "balanced" / "saver"
                         powercfg | pmset (lowpowermode; may need sudo) | powerprofilesctl
  hidden_popen_kwargs()  -> kwargs that start a background process without a console window
  venv_python(folder)    -> path of the Python inside folder/.venv on any OS
  find_chrome()          -> path of Chrome / Chromium / Edge, or None
  data_dir(name)         -> per-user app data folder (LOCALAPPDATA, ~/Library/Application Support, ~/.local/share)
  esc_listener(cb)       -> calls cb() on a global Esc press (Windows API; pynput elsewhere if installed)
  same_app(a, b)         -> compares process names with and without ".exe"
"""
from __future__ import annotations

import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

OS = platform.system()          # "Windows" | "Darwin" | "Linux" | "FreeBSD" ...
WIN, MAC = OS == "Windows", OS == "Darwin"
UNIX = not WIN


def _run(cmd: list[str], timeout: float = 3) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **hidden_popen_kwargs())
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def hidden_popen_kwargs() -> dict:
    if WIN:
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


def venv_python(folder: Path) -> Path:
    folder = Path(folder)
    for p in (folder / ".venv" / "Scripts" / "python.exe", folder / ".venv" / "bin" / "python3",
              folder / ".venv" / "bin" / "python"):
        if p.exists():
            return p
    return Path(sys.executable)


def data_dir(name: str) -> Path:
    if WIN:
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    elif MAC:
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
    return base / name


def find_chrome() -> str | None:
    if WIN:
        roots = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        for r in roots:
            for sub in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe"):
                p = Path(r) / sub
                if r and p.exists():
                    return str(p)
        return None
    if MAC:
        for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Chromium.app/Contents/MacOS/Chromium",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                  str(Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome")):
            if Path(p).exists():
                return p
        return None
    for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"):
        p = shutil.which(n)
        if p:
            return p
    return None


def same_app(a: str, b: str) -> bool:
    k = lambda s: s.lower().removesuffix(".exe").removesuffix(".app").strip()
    return k(a) == k(b)


# ------------------------------------------------------------------ front window
def front_window() -> tuple[str, str]:
    """(title, process/app name) of the window in front; ("", "") when it cannot be told."""
    try:
        if WIN:
            import psutil
            u = ctypes.windll.user32
            h = u.GetForegroundWindow()
            if not h:
                return "", ""
            n = u.GetWindowTextLengthW(h)
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(h, buf, n + 1)
            pid = ctypes.c_ulong()
            u.GetWindowThreadProcessId(h, ctypes.byref(pid))
            try:
                name = psutil.Process(pid.value).name().removesuffix(".exe")
            except Exception:
                name = ""
            return buf.value or "", name
        if MAC:
            out = _run(["osascript", "-e",
                        'tell application "System Events" to set p to first application process whose frontmost is true',
                        "-e", 'set n to name of p', "-e",
                        'try\nset t to name of front window of p\non error\nset t to ""\nend try', "-e",
                        'return n & "\n" & t'])
            name, _, title = out.partition("\n")
            return title, name
        # Linux / BSD: X11 first, then the common Wayland compositors
        if shutil.which("xdotool") and os.environ.get("DISPLAY"):
            wid = _run(["xdotool", "getactivewindow"])
            if wid:
                title = _run(["xdotool", "getwindowname", wid])
                pid = _run(["xdotool", "getwindowpid", wid])
                name = ""
                if pid.isdigit():
                    try:
                        import psutil
                        name = psutil.Process(int(pid)).name()
                    except Exception:
                        pass
                return title, name
        if shutil.which("hyprctl"):
            d = json.loads(_run(["hyprctl", "activewindow", "-j"]) or "{}")
            return d.get("title", ""), d.get("class", "")
        if shutil.which("swaymsg"):
            def walk(n):
                if n.get("focused"):
                    return n
                for c in n.get("nodes", []) + n.get("floating_nodes", []):
                    f = walk(c)
                    if f:
                        return f
            f = walk(json.loads(_run(["swaymsg", "-t", "get_tree"]) or "{}")) or {}
            return f.get("name") or "", f.get("app_id") or ""
    except Exception:
        pass
    return "", ""


# ------------------------------------------------------------------ idle time
def idle_seconds() -> float:
    try:
        if WIN:
            class LII(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
            li = LII()
            li.cbSize = ctypes.sizeof(LII)
            if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
                return 0.0
            return (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000
        if MAC:
            for line in _run(["ioreg", "-c", "IOHIDSystem", "-d", "4"]).splitlines():
                if "HIDIdleTime" in line:
                    return int(line.split("=")[-1].strip()) / 1e9
            return 0.0
        if shutil.which("xprintidle") and os.environ.get("DISPLAY"):
            v = _run(["xprintidle"])
            return int(v) / 1000 if v.isdigit() else 0.0
    except Exception:
        pass
    return 0.0


# ------------------------------------------------------------------ media keys
_VK = {"play": 0xB3, "next": 0xB0, "prev": 0xB1, "vol_up": 0xAF, "vol_down": 0xAE, "mute": 0xAD}


def _pynput(name: str) -> bool:
    try:
        from pynput.keyboard import Controller, Key
        k = {"play": Key.media_play_pause, "next": Key.media_next, "prev": Key.media_previous,
             "vol_up": Key.media_volume_up, "vol_down": Key.media_volume_down, "mute": Key.media_volume_mute}[name]
        c = Controller()
        c.press(k)
        c.release(k)
        return True
    except Exception:
        return False


def media_key(name: str, times: int = 1) -> bool:
    for _ in range(max(1, times)):
        if not _media_once(name):
            return False
    return True


def _media_once(name: str) -> bool:
    if WIN:
        try:
            vk = _VK[name]
            ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
            ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
            return True
        except Exception:
            return False
    if MAC:
        vol = {"vol_up": "set volume output volume ((output volume of (get volume settings)) + 6)",
               "vol_down": "set volume output volume ((output volume of (get volume settings)) - 6)",
               "mute": "set volume output muted (not (output muted of (get volume settings)))"}
        if name in vol:
            return subprocess.run(["osascript", "-e", vol[name]], capture_output=True).returncode == 0
        return _pynput(name)
    # Linux / BSD
    if name in ("play", "next", "prev") and shutil.which("playerctl"):
        cmd = {"play": "play-pause", "next": "next", "prev": "previous"}[name]
        if subprocess.run(["playerctl", cmd], capture_output=True).returncode == 0:
            return True
    if name in ("vol_up", "vol_down", "mute"):
        if shutil.which("wpctl"):
            arg = {"vol_up": ["set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "5%+"],
                   "vol_down": ["set-volume", "@DEFAULT_AUDIO_SINK@", "5%-"],
                   "mute": ["set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"]}[name]
            if subprocess.run(["wpctl", *arg], capture_output=True).returncode == 0:
                return True
        if shutil.which("pactl"):
            arg = {"vol_up": ["set-sink-volume", "@DEFAULT_SINK@", "+5%"],
                   "vol_down": ["set-sink-volume", "@DEFAULT_SINK@", "-5%"],
                   "mute": ["set-sink-mute", "@DEFAULT_SINK@", "toggle"]}[name]
            if subprocess.run(["pactl", *arg], capture_output=True).returncode == 0:
                return True
    return _pynput(name)


# ------------------------------------------------------------------ power plan
_WIN_PLANS = {"performance": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c", "balanced": "381b4222-f694-41f0-9685-ff5bb260df2e",
              "saver": "a1841308-3541-4fab-bc81-f71556f20b4a"}


def set_power(plan: str) -> bool:
    plan = (plan or "").lower()
    if not plan:
        return False
    if WIN:
        g = _WIN_PLANS.get(plan)
        return bool(g) and subprocess.run(["powercfg", "/setactive", g], capture_output=True,
                                          **hidden_popen_kwargs()).returncode == 0
    if MAC:   # only low-power mode can be switched; needs sudo rights without a password, else it just fails
        v = "1" if plan == "saver" else "0"
        return subprocess.run(["sudo", "-n", "pmset", "-a", "lowpowermode", v], capture_output=True).returncode == 0
    if shutil.which("powerprofilesctl"):
        prof = {"performance": "performance", "balanced": "balanced", "saver": "power-saver"}.get(plan)
        return bool(prof) and subprocess.run(["powerprofilesctl", "set", prof], capture_output=True).returncode == 0
    return False


# ------------------------------------------------------------------ global Esc key
def esc_listener(callback) -> bool:
    """Start a background global Esc listener; returns False when this OS has no way to listen."""
    if WIN:
        def loop():
            was = False
            while True:
                try:
                    down = bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
                    if down and not was:
                        callback()
                    was = down
                except Exception:
                    time.sleep(0.1)
                time.sleep(0.02)
        threading.Thread(target=loop, daemon=True, name="esc-listener").start()
        return True
    try:   # macOS needs Accessibility permission for the terminal / Python; Linux needs X11 (not pure Wayland)
        from pynput import keyboard

        def on_press(key):
            if key == keyboard.Key.esc:
                try:
                    callback()
                except Exception:
                    pass
        keyboard.Listener(on_press=on_press, daemon=True).start()
        return True
    except Exception:
        return False
