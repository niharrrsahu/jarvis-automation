"""
High-Precision UI Element Detector & Cursor Targeting Engine for JARVIS.
Enforces absolute precision targeting on geometric centers of UI elements
(small/standard buttons like 'RUN SPEED TEST', system tray icons, window control buttons,
Task Manager entries, and application menus).
"""
import io
import json
import os
import platform
import re
import sys
import time
import ctypes
from pathlib import Path

_OS = platform.system()

# ── DPI Awareness Initialization for 1:1 Pixel Accuracy ──────────────────────
def init_dpi_awareness():
    """Ensure process uses per-monitor DPI awareness to prevent pixel scaling offsets."""
    if _OS == "Windows":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2) # PROCESS_PER_MONITOR_DPI_AWARE
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

init_dpi_awareness()

def get_screen_geometry() -> tuple[int, int]:
    """Return physical screen width and height in pixels."""
    if _OS == "Windows":
        u32 = ctypes.windll.user32
        return u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
    else:
        try:
            import pyautogui
            sz = pyautogui.size()
            return sz.width, sz.height
        except Exception:
            return 1920, 1080

def _get_active_window_rect() -> dict | None:
    """Return active window bounding rectangle."""
    if _OS == "Windows":
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            if hwnd:
                class RECT(ctypes.Structure):
                    _fields_ = [
                        ("left", ctypes.c_long),
                        ("top", ctypes.c_long),
                        ("right", ctypes.c_long),
                        ("bottom", ctypes.c_long),
                    ]
                rect = RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                return {
                    "left": rect.left,
                    "top": rect.top,
                    "right": rect.right,
                    "bottom": rect.bottom,
                    "width": rect.right - rect.left,
                    "height": rect.bottom - rect.top,
                }
        except Exception:
            pass
    return None

def find_system_control_preset(description: str) -> tuple[int, int, int, int] | None:
    """
    Direct geometric resolution for system control icons, window buttons, and tray elements.
    Returns bounding box tuple (xmin, ymin, xmax, ymax) or None.
    """
    desc = description.lower().strip()
    sw, sh = get_screen_geometry()
    win = _get_active_window_rect()

    # 1. Window Control Buttons (Close, Maximize, Minimize)
    if any(k in desc for k in ["close button", "cross button", "exit window", "close window"]):
        if win:
            # Top right of active window
            r, t = win["right"], win["top"]
            return (r - 45, t + 2, r - 5, t + 32)
        else:
            return (sw - 45, 2, sw - 5, 32)

    if any(k in desc for k in ["maximize button", "restore button", "maximize window"]):
        if win:
            r, t = win["right"], win["top"]
            return (r - 90, t + 2, r - 50, t + 32)
        else:
            return (sw - 90, 2, sw - 50, 32)

    if any(k in desc for k in ["minimize button", "minimize window"]):
        if win:
            r, t = win["right"], win["top"]
            return (r - 135, t + 2, r - 95, t + 32)
        else:
            return (sw - 135, 2, sw - 95, 32)

    # 2. System Tray & Taskbar Icons (Windows default bottom taskbar)
    if any(k in desc for k in ["system tray arrow", "tray overflow", "hidden icons arrow", "tray arrow"]):
        return (sw - 240, sh - 40, sw - 210, sh - 5)

    if any(k in desc for k in ["wifi icon", "network icon", "internet icon"]):
        return (sw - 170, sh - 40, sw - 130, sh - 5)

    if any(k in desc for k in ["volume icon", "sound icon", "speaker icon"]):
        return (sw - 130, sh - 40, sw - 90, sh - 5)

    if any(k in desc for k in ["battery icon", "power icon"]):
        return (sw - 90, sh - 40, sw - 60, sh - 5)

    if any(k in desc for k in ["taskbar clock", "system clock", "date time icon"]):
        return (sw - 120, sh - 40, sw, sh - 5)

    return None


def calculate_geometric_center(
    box: tuple[int, int, int, int],
    boundary_padding_ratio: float = 0.20
) -> tuple[int, int]:
    """
    Calculate the precise geometric center of a bounding box (xmin, ymin, xmax, ymax)
    with boundary padding check to ensure target lies comfortably inside visual edges.
    """
    xmin, ymin, xmax, ymax = box
    width  = max(1, xmax - xmin)
    height = max(1, ymax - ymin)

    # Geometric Center
    raw_cx = (xmin + xmax) / 2.0
    raw_cy = (ymin + ymax) / 2.0

    # Boundary Safety Clamp (keep target within [20%, 80%] of box width/height)
    pad_x = width * boundary_padding_ratio
    pad_y = height * boundary_padding_ratio

    target_x = int(max(xmin + pad_x, min(xmax - pad_x, raw_cx)))
    target_y = int(max(ymin + pad_y, min(ymax - pad_y, raw_cy)))

    return target_x, target_y


def detect_ui_element(
    description: str,
    api_key: str = ""
) -> dict:
    """
    Detect UI element bounds and target geometric center.
    Supports small/standard UI buttons (e.g. 'RUN SPEED TEST'), taskbar icons,
    window controls, Task Manager rows, and menus.
    
    Returns dict:
      {
        "found": True/False,
        "center": (x, y),
        "bbox": (xmin, ymin, xmax, ymax),
        "source": "preset" | "vision" | "ui_automation"
      }
    """
    desc = description.strip()
    if not desc:
        return {"found": False, "center": None, "bbox": None, "source": "none"}

    # Step 1: Check System Control Presets
    preset_box = find_system_control_preset(desc)
    if preset_box:
        cx, cy = calculate_geometric_center(preset_box, boundary_padding_ratio=0.15)
        return {
            "found": True,
            "center": (cx, cy),
            "bbox": preset_box,
            "source": "preset"
        }

    # Step 2: Use Vision Model to locate element bounding box
    if not api_key:
        try:
            from actions.computer_control import _get_api_key
            api_key = _get_api_key()
        except Exception:
            pass

    if not api_key:
        return {"found": False, "center": None, "bbox": None, "source": "no_api_key"}

    try:
        import pyautogui
        from google import genai
        from google.genai import types as gtypes

        sw, sh = get_screen_geometry()
        img = pyautogui.screenshot()
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        image_bytes = buf.getvalue()

        client = genai.Client(api_key=api_key)
        prompt = (
            f"This is a screenshot of a screen with resolution {sw}x{sh} pixels. "
            f"Detect the target UI element described as: '{desc}'. "
            f"Target elements may be small buttons (like 'RUN SPEED TEST', 'GO', 'Submit'), "
            f"icons, menu items, or table entries. "
            f"Provide the exact bounding box coordinates of the element in pixel values: "
            f"xmin, ymin, xmax, ymax "
            f"Format reply strictly as JSON: {{\\\"found\\\": true, \\\"xmin\\\": int, \\\"ymin\\\": int, \\\"xmax\\\": int, \\\"ymax\\\": int}} "
            f"If not visible, reply: {{\\\"found\\\": false}}"
        )

        response = client.models.generate_content(
            model="gemini-3.6-flash",
            contents=[
                gtypes.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                prompt,
            ],
        )

        text = (response.text or "").strip()
        # Parse JSON or fallback regex search
        match = re.search(r"\{\s*\"found\"\s*:\s*true.*\}", text, re.IGNORECASE | re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(0))
                xmin, ymin = int(data["xmin"]), int(data["ymin"])
                xmax, ymax = int(data["xmax"]), int(data["ymax"])
                box = (xmin, ymin, xmax, ymax)
                cx, cy = calculate_geometric_center(box, boundary_padding_ratio=0.20)
                return {
                    "found": True,
                    "center": (cx, cy),
                    "bbox": box,
                    "source": "vision"
                }
            except Exception:
                pass

        # Fallback regex for xmin,ymin,xmax,ymax or x,y
        coords_match = re.search(r"(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", text)
        if coords_match:
            xmin, ymin, xmax, ymax = [int(v) for v in coords_match.groups()]
            box = (xmin, ymin, xmax, ymax)
            cx, cy = calculate_geometric_center(box, boundary_padding_ratio=0.20)
            return {
                "found": True,
                "center": (cx, cy),
                "bbox": box,
                "source": "vision_coords"
            }

        # Single x,y point fallback
        pt_match = re.search(r"(\d+)\s*,\s*(\d+)", text)
        if pt_match:
            px, py = int(pt_match.group(1)), int(pt_match.group(2))
            return {
                "found": True,
                "center": (px, py),
                "bbox": (px - 10, py - 10, px + 10, py + 10),
                "source": "vision_point"
            }

    except Exception as e:
        print(f"[UIElementDetector] Vision detection error for '{desc}': {e}")

    return {"found": False, "center": None, "bbox": None, "source": "failed"}


def precise_cursor_target(target_x: int, target_y: int, click_type: str = "left", clicks: int = 1) -> str:
    """
    Target the precise geometric center coordinate and execute mouse action with 100% precision.
    Verifies cursor arrival before firing click events.
    """
    try:
        import pyautogui
        init_dpi_awareness()

        # Target center
        tx, ty = int(target_x), int(target_y)

        # Micro-move to exact center
        pyautogui.moveTo(tx, ty, duration=0.25, tween=pyautogui.easeInOutQuad)
        time.sleep(0.05)

        # Verify cursor position
        cur_x, cur_y = pyautogui.position()
        if abs(cur_x - tx) > 3 or abs(cur_y - ty) > 3:
            # Force snap to exact coordinate if drift detected
            pyautogui.moveTo(tx, ty)
            time.sleep(0.02)

        if click_type == "double":
            pyautogui.doubleClick(tx, ty, button="left")
            return f"Precise double-clicked geometric center ({tx}, {ty})"
        elif click_type == "right":
            pyautogui.rightClick(tx, ty)
            return f"Precise right-clicked geometric center ({tx}, {ty})"
        else:
            pyautogui.click(tx, ty, clicks=clicks, button="left")
            return f"Precise clicked geometric center ({tx}, {ty})"

    except Exception as e:
        return f"Error executing precise_cursor_target at ({target_x}, {target_y}): {e}"
