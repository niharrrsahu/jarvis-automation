#computer_control.py
import io
import json
import platform
import re
import string
import subprocess
import sys

if platform.system() == "Windows":
    _WIN_HIDE: dict = {"creationflags": subprocess.CREATE_NO_WINDOW}
else:
    _WIN_HIDE: dict = {}
import time
import random
from pathlib import Path

try:
    import pyautogui
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE    = 0.05
    _PYAUTOGUI = True
except ImportError:
    _PYAUTOGUI = False

try:
    import pyperclip
    _PYPERCLIP = True
except ImportError:
    _PYPERCLIP = False

def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


_BASE         = _base_dir()
_CONFIG_PATH  = _BASE / "config" / "api_keys.json"
_MEMORY_PATH  = _BASE / "memory" / "long_term.json"

def _load_config() -> dict:
    try:
        return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}

def _platform_os() -> str:
    return {"Windows": "windows", "Darwin": "mac", "Linux": "linux"}.get(
        platform.system(), "linux"
    )

def _get_os() -> str:
    return _load_config().get("os_system", _platform_os()).lower()


def _get_api_key() -> str:
    return _load_config().get("gemini_api_key", "")

_SAFE_SCREENSHOT_ROOTS = (
    Path.home(),
)

def _safe_screenshot_path(requested: str | None) -> Path:
    fallback = Path.home() / "Desktop" / "jarvis_screenshot.png"
    if not requested:
        return fallback
    try:
        p = Path(requested).expanduser().resolve()
        for root in _SAFE_SCREENSHOT_ROOTS:
            if p.is_relative_to(root.resolve()):
                p.parent.mkdir(parents=True, exist_ok=True)
                return p
    except Exception:
        pass
    return fallback

def _require_pyautogui():
    if not _PYAUTOGUI:
        raise RuntimeError("PyAutoGUI not installed. Run: pip install pyautogui")

_FIRST_NAMES = [
    "Alex", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Drew", "Quinn",
    "Avery", "Blake", "Cameron", "Dakota", "Emerson", "Finley", "Harper",
]
_LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
    "Davis", "Wilson", "Moore", "Taylor", "Anderson", "Thomas", "Jackson",
]
_DOMAINS = ["gmail.com", "yahoo.com", "outlook.com", "proton.me", "mail.com"]


def _random_data(data_type: str) -> str:
    dt = data_type.lower().strip()

    if dt == "first_name":
        return random.choice(_FIRST_NAMES)

    if dt == "last_name":
        return random.choice(_LAST_NAMES)

    if dt == "name":
        return f"{random.choice(_FIRST_NAMES)} {random.choice(_LAST_NAMES)}"

    if dt == "email":
        first = random.choice(_FIRST_NAMES).lower()
        last  = random.choice(_LAST_NAMES).lower()
        num   = random.randint(10, 999)
        return f"{first}.{last}{num}@{random.choice(_DOMAINS)}"

    if dt == "username":
        return f"{random.choice(_FIRST_NAMES).lower()}{random.randint(100, 9999)}"

    if dt == "password":
        chars = string.ascii_letters + string.digits + "!@#$%"
        raw   = (
            random.choice(string.ascii_uppercase)
            + random.choice(string.digits)
            + random.choice("!@#$%")
            + "".join(random.choices(chars, k=9))
        )
        return "".join(random.sample(raw, len(raw)))

    if dt == "phone":
        return f"+1{random.randint(200,999)}{random.randint(1_000_000, 9_999_999)}"

    if dt == "birthday":
        y = random.randint(1980, 2000)
        m = random.randint(1, 12)
        d = random.randint(1, 28)
        return f"{m:02d}/{d:02d}/{y}"

    if dt == "address":
        num    = random.randint(100, 9999)
        street = random.choice(["Main St", "Oak Ave", "Park Blvd", "Elm St", "Cedar Ln"])
        return f"{num} {street}"

    if dt == "zip_code":
        return str(random.randint(10000, 99999))

    if dt == "city":
        return random.choice(["New York", "Los Angeles", "Chicago", "Houston", "Phoenix"])

    return f"random_{data_type}_{random.randint(1000, 9999)}"

def _user_profile() -> dict:
    """Read identity fields from long-term memory."""
    try:
        if _MEMORY_PATH.exists():
            data     = json.loads(_MEMORY_PATH.read_text(encoding="utf-8"))
            identity = data.get("identity", {})
            return {k: v.get("value", "") for k, v in identity.items()}
    except Exception:
        pass
    return {}

def _type(text: str, interval: float = 0.03) -> str:
    _require_pyautogui()
    time.sleep(0.15)
    if _PYPERCLIP:
        pyperclip.copy(text)
        time.sleep(0.08)
        paste_key = "command" if _get_os() == "mac" else "ctrl"
        pyautogui.hotkey(paste_key, "v")
        return f"Typed via clipboard paste: {text[:60]}{'…' if len(text) > 60 else ''}"
    pyautogui.typewrite(text, interval=interval)
    return f"Typed: {text[:60]}{'…' if len(text) > 60 else ''}"


def _smart_type(text: str, clear_first: bool = True) -> str:
    _require_pyautogui()
    if clear_first:
        _clear_field()
        time.sleep(0.1)

    if _PYPERCLIP:
        pyperclip.copy(text)
        time.sleep(0.08)
        paste_key = "command" if _get_os() == "mac" else "ctrl"
        pyautogui.hotkey(paste_key, "v")
        return f"Smart-typed via clipboard paste: {text[:60]}{'…' if len(text) > 60 else ''}"

    pyautogui.typewrite(text, interval=0.04)
    return f"Smart-typed: {text[:60]}{'…' if len(text) > 60 else ''}"


def _click(x=None, y=None, button: str = "left", clicks: int = 1) -> str:
    _require_pyautogui()
    if x is not None and y is not None:
        try:
            from actions.ui_element_detector import precise_cursor_target
            c_type = "double" if clicks == 2 else ("right" if button == "right" else "left")
            return precise_cursor_target(int(x), int(y), click_type=c_type, clicks=clicks)
        except Exception:
            pyautogui.click(int(x), int(y), button=button, clicks=clicks)
            return f"{'Double-c' if clicks == 2 else 'C'}licked ({x}, {y}) [{button}]"
    pyautogui.click(button=button, clicks=clicks)
    return f"Clicked at current position [{button}]"


def _hotkey(*keys) -> str:
    _require_pyautogui()
    pyautogui.hotkey(*keys)
    return f"Hotkey: {'+'.join(keys)}"


def _press(key: str) -> str:
    _require_pyautogui()
    pyautogui.press(key)
    return f"Pressed: {key}"


def _scroll(direction: str = "down", amount: int = 3) -> str:
    _require_pyautogui()
    vertical   = direction in ("up", "down")
    clicks     = amount if direction in ("up", "right") else -amount
    pyautogui.scroll(clicks) if vertical else pyautogui.hscroll(clicks)
    return f"Scrolled {direction} ×{amount}"


def _human_move(x: int, y: int, duration: float = 0.4) -> str:
    _require_pyautogui()
    try:
        pyautogui.moveTo(x, y, duration=duration, tween=pyautogui.easeInOutQuad)
    except Exception:
        pyautogui.moveTo(x, y, duration=duration)
    return f"Cursor moved smoothly → ({x}, {y})"

def _human_scroll(direction: str = "down", amount: int = 5) -> str:
    _require_pyautogui()
    steps = min(max(amount, 1), 15)
    clicks = 1 if direction in ("up", "right") else -1
    for _ in range(steps):
        if direction in ("up", "down"):
            pyautogui.scroll(clicks * 50)
        else:
            pyautogui.hscroll(clicks * 50)
        time.sleep(0.03)
    return f"Smooth 2-finger scroll {direction} ×{amount}"

def _get_multi_monitor_info() -> list[dict]:
    monitors = []
    if platform.system() == "Windows":
        try:
            import ctypes
            user32 = ctypes.windll.user32

            class RECT(ctypes.Structure):
                _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                            ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

            class MONITORINFOEX(ctypes.Structure):
                _fields_ = [
                    ("cbSize", ctypes.c_ulong),
                    ("rcMonitor", RECT),
                    ("rcWork", RECT),
                    ("dwFlags", ctypes.c_ulong),
                    ("szDevice", ctypes.c_wchar * 32),
                ]

            @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(RECT), ctypes.c_void_p)
            def monitor_enum_proc(hMonitor, hdcMonitor, lprcMonitor, dwData):
                mi = MONITORINFOEX()
                mi.cbSize = ctypes.sizeof(MONITORINFOEX)
                if user32.GetMonitorInfoW(hMonitor, ctypes.byref(mi)):
                    r = mi.rcMonitor
                    monitors.append({
                        "device": mi.szDevice,
                        "primary": bool(mi.dwFlags & 1),
                        "bounds": {"left": r.left, "top": r.top, "right": r.right, "bottom": r.bottom,
                                   "width": r.right - r.left, "height": r.bottom - r.top}
                    })
                return True

            user32.EnumDisplayMonitors(0, 0, monitor_enum_proc, 0)
        except Exception as e:
            print(f"[ComputerControl] Monitor enum error: {e}")
    if not monitors and _PYAUTOGUI:
        sw, sh = pyautogui.size()
        monitors.append({"device": "PRIMARY", "primary": True, "bounds": {"left": 0, "top": 0, "right": sw, "bottom": sh, "width": sw, "height": sh}})
    return monitors

def _get_driverless_pc_state() -> dict:
    _require_pyautogui()
    from actions.system_monitor import get_system_status
    mx, my = pyautogui.position()
    sw, sh = pyautogui.size()
    status = get_system_status()
    return {
        "mouse_position": {"x": mx, "y": my},
        "screen_size": {"width": sw, "height": sh},
        "monitors": _get_multi_monitor_info(),
        "active_window": status.get("active_window", "Unknown"),
        "active_process": status.get("active_process", "Unknown"),
        "cpu_percent": status.get("cpu_percent"),
        "ram_percent": status.get("ram_percent"),
        "gpu_percent": status.get("gpu_percent"),
    }

def _move(x: int, y: int, duration: float = 0.4) -> str:
    return _human_move(x, y, duration)


def _drag(x1: int, y1: int, x2: int, y2: int, duration: float = 0.5) -> str:
    _require_pyautogui()
    pyautogui.moveTo(x1, y1, duration=0.2)
    pyautogui.dragTo(x2, y2, duration=duration, button="left")
    return f"Dragged ({x1},{y1}) → ({x2},{y2})"


def _clipboard_get() -> str:
    if _PYPERCLIP:
        return pyperclip.paste()
    _hotkey("ctrl", "c")
    time.sleep(0.2)
    return "(copied — pyperclip unavailable for read)"


def _clipboard_paste(text: str) -> str:
    if _PYPERCLIP:
        pyperclip.copy(text)
        time.sleep(0.1)
        _require_pyautogui()
        paste_key = "command" if _get_os() == "mac" else "ctrl"
        pyautogui.hotkey(paste_key, "v")
        return f"Pasted: {text[:60]}{'…' if len(text) > 60 else ''}"
    return "pyperclip not available"


def _screenshot(save_path: str | None = None) -> str:
    _require_pyautogui()
    path = _safe_screenshot_path(save_path)
    img  = pyautogui.screenshot()
    img.save(str(path))
    return f"Screenshot saved: {path}"


def _clear_field() -> str:
    _require_pyautogui()
    select_key = "command" if _get_os() == "mac" else "ctrl"
    pyautogui.hotkey(select_key, "a")
    time.sleep(0.1)
    pyautogui.press("delete")
    return "Field cleared"

def _focus_window_ctypes(title: str) -> bool:
    try:
        import ctypes
        user32 = ctypes.windll.user32
        found_hwnd = None
        title_lower = title.lower()

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def enum_windows_proc(hwnd, lparam):
            nonlocal found_hwnd
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buff, length + 1)
                    if title_lower in buff.value.lower():
                        found_hwnd = hwnd
                        return False
            return True

        user32.EnumWindows(enum_windows_proc, 0)
        if found_hwnd:
            user32.ShowWindow(found_hwnd, 9)
            user32.SetForegroundWindow(found_hwnd)
            return True
    except Exception as e:
        print(f"[ComputerControl] ctypes focus error: {e}")
    return False

def _focus_window(title: str) -> str:
    os_name = _get_os()

    if os_name == "windows":
        if title and _focus_window_ctypes(title):
            time.sleep(0.2)
            return f"Focused window: {title}"
        try:
            script = f'(New-Object -ComObject WScript.Shell).AppActivate("{title}")'
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True, timeout=5, **_WIN_HIDE,
            )
            time.sleep(0.3)
            return f"Focused window: {title}"
        except Exception as e:
            return f"focus_window (Windows) failed: {e}"

    if os_name == "mac":
        script = (
            f'tell application "System Events" to '
            f'set frontmost of (first process whose name contains "{title}") to true'
        )
        try:
            subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, timeout=5,
            )
            time.sleep(0.3)
            return f"Focused window: {title}"
        except Exception as e:
            return f"focus_window (macOS) failed: {e}"

    if os_name == "linux":
        try:
            result = subprocess.run(
                ["wmctrl", "-a", title],
                capture_output=True, timeout=5,
            )
            if result.returncode == 0:
                time.sleep(0.3)
                return f"Focused window: {title}"
        except FileNotFoundError:
            pass
        try:
            result = subprocess.run(
                ["xdotool", "search", "--name", title, "windowactivate"],
                capture_output=True, timeout=5,
            )
            time.sleep(0.3)
            return f"Focused window: {title}"
        except FileNotFoundError:
            return "focus_window (Linux) requires wmctrl or xdotool"
        except Exception as e:
            return f"focus_window (Linux) failed: {e}"

    return f"focus_window: unknown OS '{os_name}'"

def _screen_find(description: str) -> tuple[int, int] | None:
    try:
        from actions.ui_element_detector import detect_ui_element
        res = detect_ui_element(description)
        if res.get("found") and res.get("center"):
            return res["center"]
    except Exception as e:
        print(f"[ComputerControl] ⚠️ ui_element_detector failed: {e}")

    api_key = _get_api_key()
    if not api_key:
        print("[ComputerControl] ⚠️ No API key for screen_find")
        return None

    try:
        from google import genai
        from google.genai import types as gtypes

        _require_pyautogui()
        w, h  = pyautogui.size()
        img   = pyautogui.screenshot()
        buf   = io.BytesIO()
        img.save(buf, format="PNG")
        image_bytes = buf.getvalue()

        client = genai.Client(api_key=api_key)
        prompt = (
            f"This is a screenshot of a {w}×{h} pixel screen. "
            f"Locate the UI element described as: '{description}'. "
            f"Reply with ONLY the center coordinates as: x,y "
            f"If the element is not visible, reply: NOT_FOUND"
        )

        response = client.models.generate_content(
            model="gemini-3.6-flash",
            contents=[
                gtypes.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                prompt,
            ],
        )

        text = (response.text or "").strip()
        if "NOT_FOUND" in text.upper():
            return None

        match = re.search(r"(\d+)\s*,\s*(\d+)", text)
        if match:
            return int(match.group(1)), int(match.group(2))

    except Exception as e:
        print(f"[ComputerControl] ⚠️ screen_find fallback failed: {e}")

    return None

def _type_address_bar(text: str, title: str = "Chrome", press_enter: bool = False) -> str:
    _require_pyautogui()
    if title:
        _focus_window(title)
        time.sleep(0.3)
    k = "command" if _get_os() == "mac" else "ctrl"
    pyautogui.hotkey(k, "l")
    time.sleep(0.2)
    if text:
        pyautogui.typewrite(text, interval=0.05)
    if press_enter:
        time.sleep(0.2)
        pyautogui.press("enter")
        return f"Typed '{text}' into {title or 'browser'} address bar and pressed Enter"
    return f"Typed '{text}' into {title or 'browser'} address bar (auto-suggest ready)"

def computer_control(
    parameters: dict,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    """
    Dispatch table for all computer control actions.

    parameters keys (all optional unless noted):
      action        : (required) one of the actions listed below
      text          : text to type or paste
      x, y          : screen coordinates
      button        : 'left' | 'right' (default: left)
      keys          : hotkey string, e.g. 'ctrl+c'
      key           : single key name, e.g. 'enter'
      direction     : 'up' | 'down' | 'left' | 'right'
      amount        : scroll amount (default: 3)
      seconds       : wait duration
      title         : window title fragment for focus_window
      description   : natural-language element description for screen_find/click
      type          : data type for random_data
      field         : memory field name for user_data
      clear_first   : bool, clear field before typing (default: true)
      path          : save path for screenshot (must be inside home dir)

    Actions:
      type          — type text at cursor
      smart_type    — clear field + type (clipboard-backed)
      click         — left click
      double_click  — double left click
      right_click   — right click
      move          — move mouse
      drag          — click-drag between two points
      hotkey        — key combination
      press         — single key
      scroll        — scroll the wheel
      copy          — read clipboard
      paste         — write + paste clipboard
      screenshot    — capture screen (safe path only)
      wait          — sleep N seconds
      clear_field   — select-all + delete
      focus_window  — bring window to foreground
      screen_find   — AI element finder (returns x,y)
      screen_click  — AI element finder + click
      random_data   — generate fake form data
      user_data     — pull real data from memory
    """
    params = parameters or {}
    action = params.get("action", "").lower().strip()
    title  = params.get("title", "").strip()

    if not action:
        return "No action specified for computer_control."

    if player:
        player.write_log(f"[Computer] {action}")

    print(f"[ComputerControl] ▶ {action}  {params}")

    if title and action != "focus_window":
        _focus_window(title)

    try:

        if action == "type":
            return _type(params.get("text", ""))

        if action == "smart_type":
            return _smart_type(
                params.get("text", ""),
                clear_first=params.get("clear_first", True),
            )

        if action in ("click", "left_click"):
            return _click(params.get("x"), params.get("y"), "left", 1)

        if action == "double_click":
            return _click(params.get("x"), params.get("y"), "left", 2)

        if action == "right_click":
            return _click(params.get("x"), params.get("y"), "right", 1)

        if action == "move":
            return _move(int(params.get("x", 0)), int(params.get("y", 0)))

        if action == "drag":
            return _drag(
                int(params.get("x1", 0)), int(params.get("y1", 0)),
                int(params.get("x2", 0)), int(params.get("y2", 0)),
            )

        if action == "hotkey":
            raw  = params.get("keys", "")
            keys = [k.strip() for k in raw.split("+")] if isinstance(raw, str) else raw
            return _hotkey(*keys)

        if action == "press":
            return _press(params.get("key", "enter"))

        if action == "scroll":
            return _human_scroll(
                direction=params.get("direction", "down"),
                amount=int(params.get("amount", 5)),
            )

        if action in ("pc_state", "driverless_state", "active_window"):
            state = _get_driverless_pc_state()
            return json.dumps(state, ensure_ascii=False)

        if action == "copy":
            return _clipboard_get()

        if action == "paste":
            return _clipboard_paste(params.get("text", ""))

        if action == "screenshot":
            return _screenshot(params.get("path"))

        if action == "screen_find":
            coords = _screen_find(params.get("description", ""))
            return f"{coords[0]},{coords[1]}" if coords else "NOT_FOUND"

        if action in ("screen_click", "precise_click", "detect_and_click"):
            desc   = params.get("description", "")
            try:
                from actions.ui_element_detector import detect_ui_element, precise_cursor_target
                res = detect_ui_element(desc)
                if res.get("found") and res.get("center"):
                    cx, cy = res["center"]
                    c_type = params.get("button", "left")
                    if params.get("clicks", 1) == 2:
                        c_type = "double"
                    msg = precise_cursor_target(cx, cy, click_type=c_type)
                    return f"100% Precision target '{desc}' at {res['center']} (BBox: {res.get('bbox')} via {res.get('source')}): {msg}"
            except Exception as e:
                print(f"[ComputerControl] precise_click fallback to _screen_find: {e}")

            coords = _screen_find(desc)
            if coords:
                time.sleep(0.1)
                _click(x=coords[0], y=coords[1])
                return f"Clicked '{desc}' at {coords}"
            return f"Element not found on screen: '{desc}'"

        if action in ("speed_test", "run_speed_test", "internet_speed_test"):
            from actions.speed_test_controller import execute_speed_test
            return execute_speed_test(params)

        if action == "detect_element":
            desc = params.get("description", "")
            from actions.ui_element_detector import detect_ui_element
            res = detect_ui_element(desc)
            return json.dumps(res, ensure_ascii=False)

        if action == "wait":
            secs = float(params.get("seconds", 1.0))
            secs = min(secs, 30.0)
            time.sleep(secs)
            return f"Waited {secs}s"

        if action == "switch_app":
            app_key = "command" if _get_os() == "mac" else "alt"
            return _hotkey(app_key, "tab")

        if action == "show_desktop":
            desk_key = "command" if _get_os() == "mac" else "win"
            sub_key  = "f3" if _get_os() == "mac" else "d"
            return _hotkey(desk_key, sub_key)

        if action == "task_manager":
            return _hotkey("ctrl", "shift", "esc")

        if action == "snap_left":
            return _hotkey("win", "left")

        if action == "snap_right":
            return _hotkey("win", "right")

        if action == "new_tab":
            target_title = title or params.get("window", "")
            if target_title:
                _focus_window(target_title)
                time.sleep(0.2)
            k = "command" if _get_os() == "mac" else "ctrl"
            if target_title and "notepad" in target_title.lower():
                _hotkey(k, "n")
                return f"New tab opened in {target_title}"
            _hotkey(k, "t")
            return "New tab opened."

        if action in ("close_tab", "cut_tab"):
            target_title = title or params.get("window", "")
            if target_title:
                _focus_window(target_title)
                time.sleep(0.15)
            k = "command" if _get_os() == "mac" else "ctrl"
            return _hotkey(k, "w")

        if action in ("next_tab", "switch_next_tab"):
            target_title = title or params.get("window", "")
            if target_title:
                _focus_window(target_title)
                time.sleep(0.15)
            k = "command" if _get_os() == "mac" else "ctrl"
            return _hotkey(k, "tab")

        if action in ("prev_tab", "previous_tab", "switch_prev_tab"):
            target_title = title or params.get("window", "")
            if target_title:
                _focus_window(target_title)
                time.sleep(0.15)
            k = "command" if _get_os() == "mac" else "ctrl"
            return _hotkey(k, "shift", "tab")

        if action in ("reopen_tab", "undo_close_tab"):
            target_title = title or params.get("window", "")
            if target_title:
                _focus_window(target_title)
                time.sleep(0.15)
            k = "command" if _get_os() == "mac" else "ctrl"
            return _hotkey(k, "shift", "t")

        if action in ("refresh", "refresh_page", "reload"):
            target_title = title or params.get("window", "")
            if target_title:
                _focus_window(target_title)
                time.sleep(0.15)
            return _press("f5")

        if action in ("scroll_up", "scroll_down"):
            direction = "up" if action == "scroll_up" else "down"
            return _human_scroll(direction=direction, amount=int(params.get("amount", 5)))

        if action in ("gesture", "swipe_left", "swipe_right", "swipe_up", "swipe_down", "pinch_in", "pinch_out"):
            gtype = params.get("gesture_type", action)
            _require_pyautogui()
            w, h = pyautogui.size()
            cx, cy = w // 2, h // 2
            if gtype in ("swipe_left", "left"):
                return _drag(cx + 200, cy, cx - 200, cy, duration=0.3)
            elif gtype in ("swipe_right", "right"):
                return _drag(cx - 200, cy, cx + 200, cy, duration=0.3)
            elif gtype in ("swipe_up", "up"):
                return _drag(cx, cy + 200, cx, cy - 200, duration=0.3)
            elif gtype in ("swipe_down", "down"):
                return _drag(cx, cy - 200, cx, cy + 200, duration=0.3)
            elif gtype in ("pinch_in", "zoom_out"):
                k = "command" if _get_os() == "mac" else "ctrl"
                return _hotkey(k, "-")
            elif gtype in ("pinch_out", "zoom_in"):
                k = "command" if _get_os() == "mac" else "ctrl"
                return _hotkey(k, "=")
            return f"Gesture completed: {gtype}"

        if action in ("type_address_bar", "search_address_bar", "address_bar"):
            return _type_address_bar(
                text=params.get("text", params.get("query", "")),
                title=params.get("title", "Chrome"),
                press_enter=params.get("press_enter", False),
            )

        if action == "clear_field":
            return _clear_field()

        if action == "focus_window":
            return _focus_window(params.get("title", ""))

        if action == "random_data":
            dt     = params.get("type", "name")
            result = _random_data(dt)
            print(f"[ComputerControl] 🎲 random {dt} → {result}")
            return result

        if action == "user_data":
            field   = params.get("field", "name")
            profile = _user_profile()
            value   = profile.get(field, "")
            if not value:
                value = _random_data(field)
                print(f"[ComputerControl] ⚠️ No '{field}' in memory, using random: {value}")
            return value

        return f"Unknown action: '{action}'"

    except Exception as e:
        print(f"[ComputerControl] ❌ {action}: {e}")
        return f"computer_control '{action}' failed: {e}"


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "computer_control",
    "description": "Direct autonomous computer control: type, click, hotkeys, smooth 2-finger scroll, gestures, tab control (new_tab, close_tab, next_tab, prev_tab, reopen_tab, refresh_page), OS shortcuts (switch_app, show_desktop, task_manager, snap_left/right), screenshots, pc_state / driverless_state live sensing.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "type | smart_type | type_address_bar | click | double_click | right_click | hotkey | press | scroll | scroll_up | scroll_down | move | copy | paste | screenshot | wait | clear_field | focus_window | screen_find | screen_click | random_data | user_data | switch_app | show_desktop | task_manager | snap_left | snap_right | new_tab | close_tab | next_tab | prev_tab | reopen_tab | refresh_page | gesture | swipe_left | swipe_right | swipe_up | swipe_down | pinch_in | pinch_out | pc_state | driverless_state"
            },
            "press_enter": {
                "type": "BOOLEAN",
                "description": "Press enter after typing in address bar (default: false)"
            },
            "text": {
                "type": "STRING",
                "description": "Text to type or paste"
            },
            "x": {
                "type": "INTEGER",
                "description": "X coordinate"
            },
            "y": {
                "type": "INTEGER",
                "description": "Y coordinate"
            },
            "keys": {
                "type": "STRING",
                "description": "Key combination e.g. 'ctrl+c'"
            },
            "key": {
                "type": "STRING",
                "description": "Single key e.g. 'enter'"
            },
            "direction": {
                "type": "STRING",
                "description": "up | down | left | right"
            },
            "gesture_type": {
                "type": "STRING",
                "description": "swipe_left | swipe_right | swipe_up | swipe_down | pinch_in | pinch_out"
            },
            "amount": {
                "type": "INTEGER",
                "description": "Scroll amount (default: 3)"
            },
            "seconds": {
                "type": "NUMBER",
                "description": "Seconds to wait"
            },
            "title": {
                "type": "STRING",
                "description": "Window title for focus_window"
            },
            "description": {
                "type": "STRING",
                "description": "Element description for screen_find/screen_click"
            },
            "type": {
                "type": "STRING",
                "description": "Data type for random_data"
            },
            "field": {
                "type": "STRING",
                "description": "Field for user_data: name|email|city"
            },
            "clear_first": {
                "type": "BOOLEAN",
                "description": "Clear field before typing (default: true)"
            },
            "path": {
                "type": "STRING",
                "description": "Save path for screenshot"
            }
        },
        "required": [
            "action"
        ]
    },
    "handler": computer_control,
}
