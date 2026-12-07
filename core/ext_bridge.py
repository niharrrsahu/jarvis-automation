"""
JARVIS Link bridge — the local end of the "JARVIS Link" Chrome extension (chrome_extension/).

The extension runs inside the user's own Chrome (their own logins) and connects to ws://127.0.0.1:9334.
Only this computer can connect, and only the JARVIS Link extension (checked by its fixed extension ID).

    from core import ext_bridge
    ext_bridge.start()                      # once; safe to call again
    if ext_bridge.connected():
        ext_bridge.call("open", {"url": "https://example.com"})
"""
from __future__ import annotations

import asyncio
import itertools
import json
import threading

HOST, PORT = "127.0.0.1", 9334
EXT_ID = "dcaljnfgjnonmkmphbplendmldefdlhj"

_loop: asyncio.AbstractEventLoop | None = None
_client = None
_info: dict = {}
_pending: dict[int, asyncio.Future] = {}
_ids = itertools.count(1)
_started = threading.Event()
_lock = threading.Lock()
_error = ""


async def _handler(ws):
    global _client, _info
    old, _client = _client, ws
    if old is not None:
        try:
            await old.close()
        except Exception:
            pass
    try:
        async for raw in ws:
            try:
                m = json.loads(raw)
            except Exception:
                continue
            if "hello" in m:
                _info = {"version": m.get("version")}
                print(f"[JarvisLink] Chrome extension connected (v{m.get('version')})")
                continue
            fut = _pending.pop(m.get("id"), None) if "id" in m else None
            if fut and not fut.done():
                if m.get("ok"):
                    fut.set_result(m.get("result"))
                else:
                    fut.set_exception(RuntimeError(m.get("error") or "extension error"))
    finally:
        if _client is ws:
            _client = None
            for f in list(_pending.values()):
                if not f.done():
                    f.set_exception(RuntimeError("Chrome extension disconnected"))
            _pending.clear()


async def _main():
    global _error
    import logging
    from websockets.asyncio.server import serve
    logging.getLogger("websockets.server").setLevel(logging.CRITICAL)   # a refused stranger is not an error
    try:
        async with serve(_handler, HOST, PORT, origins=[f"chrome-extension://{EXT_ID}"], max_size=8 * 1024 * 1024):
            _started.set()
            await asyncio.Future()
    except OSError as e:
        _error = f"port {PORT} busy: {e}"
        _started.set()


def start() -> bool:
    """Start the bridge in a background thread (once). Returns False if it could not start."""
    global _loop
    with _lock:
        if _loop is None:
            _loop = asyncio.new_event_loop()
            threading.Thread(target=lambda: _loop.run_until_complete(_main()), daemon=True, name="jarvis-link").start()
    _started.wait(5)
    return not _error


def connected() -> bool:
    return _client is not None


def status() -> str:
    if _error:
        return "JARVIS Link bridge not running: " + _error
    if connected():
        return f"JARVIS Link connected (extension v{_info.get('version')})"
    return "JARVIS Link waiting for the Chrome extension"


async def _send(cmd: str, args: dict):
    if _client is None:
        raise RuntimeError("JARVIS Link Chrome extension is not connected")
    i = next(_ids)
    fut = asyncio.get_running_loop().create_future()
    _pending[i] = fut
    await _client.send(json.dumps({"id": i, "cmd": cmd, "args": args}))
    return await fut


def call(cmd: str, args: dict | None = None, timeout: float = 45):
    """Run one command in the extension and return its result (raises on error / timeout)."""
    if _loop is None:
        start()
    f = asyncio.run_coroutine_threadsafe(_send(cmd, args or {}), _loop)
    try:
        return f.result(timeout)
    except TimeoutError:
        f.cancel()
        raise RuntimeError(f"JARVIS Link: '{cmd}' took too long")


def wait_connected(seconds: float) -> bool:
    import time
    t = time.time() + seconds
    while time.time() < t:
        if connected():
            return True
        time.sleep(0.25)
    return connected()
