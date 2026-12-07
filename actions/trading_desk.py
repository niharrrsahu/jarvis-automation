"""
Trading Desk link — JARVIS talks to Nihar Sahu's AI Trading Desk app (real market data, paper trading only).

"Jarvis, Reliance ka analysis batao", "what is NIFTY doing", "scan Indian stocks", "open the desk on TCS".
It reads the desk running on this laptop (http://127.0.0.1:8600) and starts it if it is not running.
Read-only: it never places orders. Everything it says describes the past and is not financial advice.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

BASE = os.environ.get("TRADING_DESK_URL", "http://127.0.0.1:8600").rstrip("/")
DESK_DIR = Path(os.environ.get("TRADING_DESK_DIR", str(Path.home() / "Documents" / "Projects" / "ai-trading-desk")))
ALIASES = {"nifty": "^NSEI", "nifty 50": "^NSEI", "nifty50": "^NSEI", "bank nifty": "^NSEBANK", "banknifty": "^NSEBANK",
           "sensex": "^BSESN", "bitcoin": "BTC-USD", "btc": "BTC-USD", "gold": "GC=F", "s&p": "^GSPC", "s&p 500": "^GSPC",
           "nasdaq": "^IXIC"}


def _get(path: str, timeout: int = 60) -> dict:
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _up() -> bool:
    try:
        return _get("/healthz", 3) is not None
    except Exception:
        try:
            urllib.request.urlopen(BASE + "/healthz", timeout=3).read()
            return True
        except Exception:
            return False


def ensure_desk() -> None:
    if _up():
        return
    py = DESK_DIR / ".venv" / "Scripts" / "python.exe"
    if not py.exists() or not (DESK_DIR / "web" / "server.py").exists():
        raise RuntimeError(f"Trading Desk not found in {DESK_DIR}.")
    subprocess.Popen([str(py), "web/server.py", "--no-browser"], cwd=str(DESK_DIR),
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(60):
        time.sleep(1)
        if _up():
            return
    raise RuntimeError("The Trading Desk did not start.")


def resolve(sym: str) -> str:
    s = (sym or "").strip()
    if not s:
        raise ValueError("Which stock or index?")
    if s.lower() in ALIASES:
        return ALIASES[s.lower()]
    if s.startswith("^") or "." in s or "-" in s or "=" in s:
        return s.upper()
    res = _get("/api/search?q=" + urllib.parse.quote(s), 20).get("results") or []
    nse = [r for r in res if r["symbol"].endswith(".NS")]
    pick = (nse or res or [{}])[0].get("symbol")
    if not pick:
        raise ValueError(f"I could not find a symbol for {sym}.")
    return pick


def _n(v, d=2):
    return "–" if v is None else f"{v:,.{d}f}"


def trading_desk(parameters: dict, player=None) -> str:
    action = str(parameters.get("action") or "analyze").lower().strip()
    try:
        ensure_desk()
        if action == "open":
            t = resolve(parameters.get("symbol") or "^NSEI")
            webbrowser.open(f"{BASE}/#stock")
            return f"Opened the Trading Desk. Search {t} there (Ctrl+K)."
        if action == "quote":
            t = resolve(parameters.get("symbol"))
            q = _get("/api/quote?ticker=" + urllib.parse.quote(t), 30)
            src = "live from the exchange via Upstox" if q.get("source") == "Upstox" else "from Yahoo, may be a few minutes late"
            return (f"{t}: {_n(q.get('price'))} {q.get('currency', '')}, {_n(q.get('change_pct'))}% today "
                    f"({src}, at {q.get('fetched_at')}).")
        if action == "scan":
            lst = str(parameters.get("market") or "india").lower()
            lst = "india" if lst.startswith(("in", "nse", "ind")) else ("us" if lst.startswith(("us", "america")) else lst)
            d = _get("/api/scan?list=" + urllib.parse.quote(lst), 180)
            rows = d.get("rows") or []
            top = [f"{r['ticker']} {r['call']} (score {r['score']}, 1M {_n(r.get('chg_1m'), 1)}%)" for r in rows[:5]]
            weak = [f"{r['ticker']} {r['call']}" for r in rows[-3:]]
            msg = (f"Scanned {d.get('got')} of {d.get('asked')} {lst} symbols. Strongest: " + "; ".join(top) +
                   ". Weakest: " + "; ".join(weak) + ". This describes the past, not a guarantee.")
            if player:
                try:
                    player.show_content(f"DESK SCAN — {lst.upper()}", "\n".join(
                        f"{r['ticker']:<14} {r['call']:<10} score {r['score']:>5}  1D {_n(r.get('chg_1d'), 1):>6}%  "
                        f"1M {_n(r.get('chg_1m'), 1):>6}%  RSI {_n(r.get('rsi14'), 0)}" for r in rows))
                except Exception:
                    pass
            return msg
        if action == "market":
            d = _get("/api/breadth?universe=50", 180)
            if d.get("loading"):
                return "Market breadth is still being built. Ask again in a minute."
            return ("NIFTY 50 breadth: " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in d.items()
                                                    if isinstance(v, (int, float)))[:700])
        # analyze (default)
        t = resolve(parameters.get("symbol"))
        d = _get("/api/analyze?ticker=" + urllib.parse.quote(t), 180)
        R, P = d["desk"], d.get("plan") or {}
        rep = P.get("replay") or {}
        reasons = "; ".join(f"{v['analyst']}: {v['vote']}" for v in R.get("votes", [])[:6])
        msg = (f"{t} as of {R.get('as_of')}: the desk says {R.get('call')} — {R.get('buys')} positive, "
               f"{R.get('neutral')} neutral, {R.get('sells')} warning. Price {_n(P.get('entry'))}. "
               f"A rules-based plan would put the stop near {_n(P.get('stop'))} and the target near {_n(P.get('target'))} "
               f"(about {P.get('horizon_days')} trading days).")
        if rep.get("target_share_of_decided_pct") is not None:
            msg += f" In this stock's past, that plan reached the target first {_n(rep['target_share_of_decided_pct'], 0)}% of the time."
        msg += " This is paper-trading research on past data, not financial advice."
        if player:
            try:
                player.show_content(f"DESK — {t}", msg + "\n\nAnalysts: " + reasons)
            except Exception:
                pass
        return msg
    except Exception as e:
        return f"Trading Desk: {e}"


TOOL = {
    "name": "trading_desk",
    "description": (
        "The user's own AI Trading Desk app (real market data, paper trading only, never places orders). "
        "analyze: the desk's call, analyst votes and a stop/target plan for a stock or index (e.g. Reliance, TCS, "
        "NIFTY, AAPL, Bitcoin). quote: latest price. scan: strongest and weakest stocks of a market (india or us). "
        "market: NIFTY 50 breadth. open: open the desk in the browser. Prefer this over web search for Indian and US "
        "stock questions. Always mention it is not financial advice."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "analyze (default) | quote | scan | market | open"},
            "symbol": {"type": "STRING", "description": "Company name or symbol, e.g. Reliance, RELIANCE.NS, NIFTY, AAPL"},
            "market": {"type": "STRING", "description": "For scan: india or us"},
        },
    },
    "handler": trading_desk,
}
