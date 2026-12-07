"""JARVIS Chrome bridge (Nihar Sahu): a real Chrome window that JARVIS (or Claude) can drive step by step.

    python tools/chrome_bridge.py start                 open Chrome (own profile, control port on 127.0.0.1 only)
    python tools/chrome_bridge.py open <url>            open a page in the current tab
    python tools/chrome_bridge.py text                  print the page's visible text
    python tools/chrome_bridge.py shot <file.png>       save a screenshot
    python tools/chrome_bridge.py click "<text>"        click the button / link with that text
    python tools/chrome_bridge.py fill "<label or placeholder>" "<value>"
    python tools/chrome_bridge.py inputs                list the boxes on the page (label, placeholder, type)
    python tools/chrome_bridge.py tabs                  list open tabs

Safety: it refuses to type into password / OTP / PIN / secret / key / token boxes. Those are typed by the
person at the keyboard, in the same window. The control port listens on this computer only.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

PORT = 9333
PROFILE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "JarvisChrome"
CHROME = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
          r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
SECRET_WORDS = re.compile(r"pass|otp|pin\b|secret|token|api.?key|cvv|card|totp|2fa|verification", re.I)


def start() -> None:
    exe = next((c for c in CHROME if Path(c).exists()), None)
    if not exe:
        sys.exit("Chrome not found.")
    PROFILE.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([exe, f"--remote-debugging-port={PORT}", "--remote-debugging-address=127.0.0.1",
                      f"--user-data-dir={PROFILE}", "--no-first-run", "--no-default-browser-check", "about:blank"])
    time.sleep(3)
    print("Chrome started (JARVIS profile).")


def _page(pw):
    b = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
    ctx = b.contexts[0]
    pages = [p for p in ctx.pages if not p.url.startswith("devtools://")]
    return b, (pages[-1] if pages else ctx.new_page())


def _is_secret(el) -> bool:
    attrs = " ".join(str(el.get_attribute(a) or "") for a in ("type", "name", "id", "placeholder", "aria-label", "autocomplete"))
    return el.get_attribute("type") == "password" or bool(SECRET_WORDS.search(attrs))


def main(argv: list[str]) -> None:
    if not argv:
        sys.exit(__doc__)
    cmd, args = argv[0], argv[1:]
    if cmd == "start":
        return start()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b, p = _page(pw)
        if cmd == "open":
            p.goto(args[0], wait_until="domcontentloaded", timeout=60000)
            p.bring_to_front()
            print(p.url)
        elif cmd == "text":
            print(p.url)
            print(p.inner_text("body")[: int(args[0]) if args else 6000])
        elif cmd == "shot":
            p.screenshot(path=args[0])
            print(args[0])
        elif cmd == "tabs":
            for i, x in enumerate(b.contexts[0].pages):
                print(i, x.url)
        elif cmd == "tab":
            x = b.contexts[0].pages[int(args[0])]
            x.bring_to_front()
            print(x.url)
        elif cmd == "inputs":
            for el in p.query_selector_all("input, textarea, select"):
                if el.is_visible():
                    print({a: el.get_attribute(a) for a in ("type", "name", "id", "placeholder", "aria-label")})
        elif cmd == "click":
            t = args[0]
            loc = p.get_by_role("button", name=t)
            if not loc.count():
                loc = p.get_by_role("link", name=t)
            if not loc.count():
                loc = p.get_by_text(t, exact=False)
            loc.first.click(timeout=15000)
            p.wait_for_timeout(1500)
            print("clicked", t, "->", p.url)
        elif cmd == "fill":
            what, value = args[0], args[1]
            loc = p.get_by_label(what)
            if not loc.count():
                loc = p.get_by_placeholder(what)
            if not loc.count():
                loc = p.locator(what)
            el = loc.first.element_handle(timeout=15000)
            if _is_secret(el):
                sys.exit("Refused: that box is for a password / OTP / PIN / key / secret. The person types it.")
            loc.first.fill(value)
            print("filled", what)
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
