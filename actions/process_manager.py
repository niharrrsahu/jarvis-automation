"""
Process manager — what is slowing the laptop down, and stop it (Nihar Sahu). Idea from Ultron's process tools.

"Jarvis, laptop slow kyun hai?" -> top apps by CPU / RAM.  "Chrome band karo" -> closes it after a HUD CONFIRM.
Windows system processes are never touched.
"""
from __future__ import annotations

import os
import time

import psutil

PROTECTED = {"system", "system idle process", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe",
             "services.exe", "lsass.exe", "svchost.exe", "explorer.exe", "dwm.exe", "fontdrvhost.exe", "memcompression",
             "msmpeng.exe", "securityhealthservice.exe", "audiodg.exe", "conhost.exe", "sihost.exe", "ctfmon.exe",
             # Linux / Unix
             "systemd", "init", "kthreadd", "dbus-daemon", "dbus-broker", "xorg", "xwayland", "gnome-shell", "kwin_x11",
             "kwin_wayland", "plasmashell", "pipewire", "wireplumber", "pulseaudio", "networkmanager", "sshd", "login",
             "gdm", "sddm", "lightdm", "polkitd", "udevd", "systemd-journald", "systemd-logind",
             # macOS
             "kernel_task", "launchd", "windowserver", "loginwindow", "dock", "finder", "systemuiserver", "coreaudiod",
             "mds", "mds_stores", "cfprefsd", "securityd", "controlcenter"}


def _snapshot(sample: float = 0.6) -> list[dict]:
    procs = list(psutil.process_iter(["pid", "name", "memory_info"]))
    for p in procs:
        try:
            p.cpu_percent(None)
        except Exception:
            pass
    time.sleep(sample)
    ncpu = psutil.cpu_count() or 1
    groups: dict[str, dict] = {}
    for p in procs:
        try:
            name = (p.info["name"] or "").strip()
            if not name or p.info["pid"] in (0, 4, os.getpid()) or name.lower() in ("system", "system idle process", "idle"):
                continue
            g = groups.setdefault(name.lower(), {"name": name, "cpu": 0.0, "mb": 0.0, "pids": []})
            g["cpu"] += p.cpu_percent(None) / ncpu
            g["mb"] += (p.info["memory_info"].rss if p.info["memory_info"] else 0) / 1048576
            g["pids"].append(p.info["pid"])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return list(groups.values())


def _top(by: str, n: int) -> str:
    rows = sorted(_snapshot(), key=lambda g: g["mb" if by == "memory" else "cpu"], reverse=True)[:n]
    vm = psutil.virtual_memory()
    head = f"CPU {psutil.cpu_percent(0.2):.0f}%, RAM {vm.percent:.0f}% used ({vm.available / 1073741824:.1f} GB free). Top apps:"
    return head + "\n" + "\n".join(f"{i + 1}. {g['name']} — CPU {g['cpu']:.0f}%, RAM {g['mb']:.0f} MB"
                                   + (f" ({len(g['pids'])} processes)" if len(g["pids"]) > 1 else "")
                                   for i, g in enumerate(rows))


def _match(target: str) -> dict | None:
    t = target.lower().strip().removesuffix(".exe")
    groups = _snapshot(0.1)
    exact = [g for g in groups if g["name"].lower().removesuffix(".exe") == t]
    part = [g for g in groups if t and t in g["name"].lower()]
    pick = exact or part
    return max(pick, key=lambda g: g["mb"]) if pick else None


def _kill(g: dict) -> str:
    done = 0
    for pid in g["pids"]:
        try:
            psutil.Process(pid).terminate()
            done += 1
        except Exception:
            pass
    gone, alive = psutil.wait_procs([psutil.Process(p) for p in g["pids"] if psutil.pid_exists(p)], timeout=4)
    for p in alive:
        try:
            p.kill()
        except Exception:
            pass
    return f"Closed {g['name']} ({done} processes, freed about {g['mb']:.0f} MB)."


def process_manager(parameters: dict, player=None) -> str:
    action = str(parameters.get("action") or "top").lower()
    target = str(parameters.get("target") or "").strip()
    n = int(parameters.get("count") or 8)
    try:
        if action in ("top", "list", "slow"):
            return _top(str(parameters.get("sort_by") or "cpu").lower(), n)
        if action == "find":
            g = _match(target)
            return f"{g['name']} is running: CPU {g['cpu']:.0f}%, RAM {g['mb']:.0f} MB, {len(g['pids'])} processes." if g \
                else f"Nothing called '{target}' is running."
        if action in ("kill", "close", "stop", "end"):
            g = _match(target)
            if not g:
                return f"Nothing called '{target}' is running."
            if g["name"].lower() in PROTECTED:
                return f"{g['name']} is a Windows system process; I will not close it."
            from core import confirm
            return confirm.request(key="process_kill", title=f"Close {g['name']}?",
                                   detail=f"{len(g['pids'])} processes, {g['mb']:.0f} MB. Unsaved work in it may be lost.",
                                   run=lambda: _kill(g))
        return "Use action top, find or kill."
    except Exception as e:
        return f"Process manager failed: {e}"


TOOL = {
    "name": "process_manager",
    "description": ("See which apps use the most CPU / RAM (why the laptop is slow) and close an app that hangs or "
                    "eats memory. action='top' (sort_by cpu|memory), 'find' with target, 'kill' with target (asks for "
                    "an on-screen confirm first; never closes Windows system processes)."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "top | find | kill"},
            "target": {"type": "STRING", "description": "App / process name, e.g. chrome, code, notepad"},
            "sort_by": {"type": "STRING", "description": "cpu (default) or memory"},
            "count": {"type": "INTEGER", "description": "How many apps to list (default 8)"},
        },
    },
    "handler": process_manager,
}
