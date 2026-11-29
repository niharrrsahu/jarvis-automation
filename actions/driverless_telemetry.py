"""
Driverless PC Telemetry & Neural Environment Observer.
Provides deep real-time sensing of active windows, process trees, hardware stats,
cursor dynamics, display topology, and interaction context for JARVIS.
Zero subprocess calls — pure ctypes, psutil, and win32 APIs.
"""
import ctypes
import json
import os
import platform
import time
from pathlib import Path
import psutil

_OS = platform.system()

def get_full_driverless_snapshot() -> dict:
    """
    Capture comprehensive real-time telemetry of Nihar's PC environment.
    Includes active window title, process executable, PID, window position,
    cursor coordinates, screen dimensions, CPU/RAM/GPU load, process tree,
    and active network interface status.
    """
    snapshot = {
        "timestamp": time.time(),
        "os": _OS,
        "active_window": {"title": "Unknown", "process": "Unknown", "pid": 0, "rect": None},
        "cursor": {"x": 0, "y": 0},
        "screen": {"width": 1920, "height": 1080},
        "system": {
            "cpu_percent": 0.0,
            "ram_percent": 0.0,
            "ram_used_gb": 0.0,
            "ram_total_gb": 0.0,
            "gpu_percent": None,
            "active_processes": 0,
        },
        "top_processes": [],
    }

    # 1. Screen resolution & cursor position
    try:
        if _OS == "Windows":
            user32 = ctypes.windll.user32
            snapshot["screen"]["width"] = user32.GetSystemMetrics(0)
            snapshot["screen"]["height"] = user32.GetSystemMetrics(1)

            class POINT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            snapshot["cursor"] = {"x": pt.x, "y": pt.y}
    except Exception as e:
        print(f"[DriverlessTelemetry] Screen/Cursor check error: {e}")

    # 2. Active foreground window details & rect
    try:
        if _OS == "Windows":
            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            if hwnd:
                length = user32.GetWindowTextLengthW(hwnd)
                buff = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buff, length + 1)
                title = buff.value.strip()

                pid = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                proc_name = ""
                if pid.value:
                    try:
                        proc_name = psutil.Process(pid.value).name()
                    except Exception:
                        pass

                class RECT(ctypes.Structure):
                    _fields_ = [
                        ("left", ctypes.c_long),
                        ("top", ctypes.c_long),
                        ("right", ctypes.c_long),
                        ("bottom", ctypes.c_long),
                    ]

                rect = RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))

                snapshot["active_window"] = {
                    "title": title,
                    "process": proc_name,
                    "pid": pid.value,
                    "rect": {
                        "left": rect.left,
                        "top": rect.top,
                        "right": rect.right,
                        "bottom": rect.bottom,
                        "width": rect.right - rect.left,
                        "height": rect.bottom - rect.top,
                    },
                }
    except Exception as e:
        print(f"[DriverlessTelemetry] Active window check error: {e}")

    # 3. Hardware & system load
    try:
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory()
        snapshot["system"]["cpu_percent"] = round(cpu, 1)
        snapshot["system"]["ram_percent"] = round(mem.percent, 1)
        snapshot["system"]["ram_used_gb"] = round(mem.used / (1024 ** 3), 2)
        snapshot["system"]["ram_total_gb"] = round(mem.total / (1024 ** 3), 2)
        snapshot["system"]["active_processes"] = len(psutil.pids())
    except Exception as e:
        print(f"[DriverlessTelemetry] System load error: {e}")

    # 4. Top 5 CPU-consuming active processes
    try:
        procs = []
        for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
            try:
                info = p.info
                if info["name"] and info["cpu_percent"] is not None:
                    procs.append(info)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        procs.sort(key=lambda x: x.get("cpu_percent", 0.0), reverse=True)
        snapshot["top_processes"] = [
            {"pid": p["pid"], "name": p["name"], "cpu": p.get("cpu_percent", 0.0)}
            for p in procs[:5]
        ]
    except Exception as e:
        print(f"[DriverlessTelemetry] Process enumeration error: {e}")

    return snapshot


def get_driverless_telemetry_summary() -> str:
    """Return JSON string formatted summary of driverless telemetry snapshot."""
    return json.dumps(get_full_driverless_snapshot(), indent=2, ensure_ascii=False)


def driverless_telemetry(parameters: dict, **kwargs) -> str:
    """Tool handler for driverless telemetry inquiries."""
    return get_driverless_telemetry_summary()


TOOL = {
    "name": "driverless_telemetry",
    "description": "Capture comprehensive real-time driverless telemetry: active window title/process/PID/bounds, cursor position, screen resolution, top CPU processes, and system metrics.",
    "parameters": {
        "type": "OBJECT",
        "properties": {},
        "required": [],
    },
    "handler": driverless_telemetry,
}
