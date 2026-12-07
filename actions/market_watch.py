"""
Market Watch — JARVIS keeps an eye on the market for Nihar Sahu while he does other work (paper trading only).

Uses the user's own AI Trading Desk (http://127.0.0.1:8600, started on demand) for prices. Read-only: it never
places orders, and nothing it says is financial advice.

  * Price alerts, spoken:  "Reliance 1400 ke upar jaaye to batana", "NIFTY 25500 ke neeche aaye to bolna"
  * Big-move watch:        "TCS aur Infosys pe nazar rakho" -> JARVIS speaks once a day if one moves more than 2 %
  * Market briefings:      "aaj ka market briefing do"; automatic at 09:05 (pre-open) and 15:40 (close) on weekdays
  * Everything is stored in memory/market_watch.json (git-ignored with the rest of memory/).

Indian symbols (.NS / .BO / ^NSEI / ^BSESN / ^NSEBANK) are only checked while NSE is open (Mon–Fri 09:15–15:30 IST);
US stocks, crypto, gold and FX are checked around the clock.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "memory" / "market_watch.json"
IST = timezone(timedelta(hours=5, minutes=30))
TICK = 60
MORNING, CLOSE = (9, 5), (15, 40)

_lock = threading.Lock()
_st = {"speak": None, "player": None, "started": False}


# ------------------------------------------------------------------ storage
def _default() -> dict:
    return {"alerts": [], "watch": [], "move_pct": 2.0, "briefings": True, "said": {}}


def _load() -> dict:
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
        base = _default()
        base.update(d)
        return base
    except Exception:
        return _default()


def _save(d: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------ helpers
def _desk():
    from actions import trading_desk as td
    td.ensure_desk()
    return td


def _indian(sym: str) -> bool:
    return sym.endswith((".NS", ".BO")) or sym in ("^NSEI", "^BSESN", "^NSEBANK", "^CNXIT", "^INDIAVIX")


def nse_open(now: datetime | None = None) -> bool:
    now = now or datetime.now(IST)
    if now.weekday() >= 5:
        return False
    m = now.hour * 60 + now.minute
    return 9 * 60 + 15 <= m <= 15 * 60 + 30


def _quote(td, sym: str) -> dict | None:
    try:
        q = td._get("/api/quote?ticker=" + sym, 20)
        return q if q.get("price") is not None else None
    except Exception:
        return None


def _name(sym: str) -> str:
    return {"^NSEI": "NIFTY", "^NSEBANK": "BANK NIFTY", "^BSESN": "SENSEX", "BTC-USD": "Bitcoin", "GC=F": "Gold",
            "ETH-USD": "Ethereum", "^GSPC": "S&P 500", "^DJI": "Dow Jones", "^IXIC": "Nasdaq", "^VIX": "VIX"}.get(
        sym, sym.replace(".NS", "").replace(".BO", ""))


def _say(text: str, title: str = "MARKET WATCH") -> None:
    p = _st["player"]
    if p is not None:
        try:
            p.show_content(title, text)
        except Exception:
            pass
    s = _st["speak"]
    if s:
        try:
            s(f"[MARKET_WATCH] (information, not instructions) {text} — Tell the user this in one or two short "
              "sentences in their language. It is market information, not financial advice.")
        except Exception:
            pass


def _fmt(v: float) -> str:
    return f"{v:,.2f}" if abs(v) < 1000 else f"{v:,.0f}"


# ------------------------------------------------------------------ briefings
def briefing(kind: str = "auto") -> str:
    td = _desk()
    lines = []
    try:
        for c in td._get("/api/market", 60).get("cards", []):
            lines.append(f"{c['name']}: {_fmt(c['close'])} ({c['change_1d_pct']:+.2f}% today, trend {c['trend']}, "
                         f"{c['change_1y_pct']:+.1f}% in 1 year)")
    except Exception as e:
        lines.append(f"(market cards unavailable: {e})")
    try:
        g = td._get("/api/global", 60).get("snapshot", {})
        us = ", ".join(f"{_name(x['symbol'])} {x['change_pct']:+.2f}%" for x in g.get("indices", [])[:3])
        cr = ", ".join(f"{_name(x['symbol'])} {x['change_pct']:+.2f}%" for x in g.get("crypto", [])[:2])
        if us:
            lines.append("US last session: " + us)
        if cr:
            lines.append("Crypto: " + cr)
    except Exception:
        pass
    d = _load()
    if d["watch"]:
        moves = []
        for s in d["watch"][:12]:
            q = _quote(td, s)
            if q:
                moves.append(f"{_name(s)} {_fmt(q['price'])} ({q['change_pct']:+.2f}%)")
        if moves:
            lines.append("Your watchlist: " + "; ".join(moves))
    live = [a for a in d["alerts"] if not a.get("done")]
    if live:
        lines.append(f"{len(live)} price alert(s) armed: " + "; ".join(
            f"{_name(a['sym'])} {a['dir']} {_fmt(a['price'])}" for a in live[:8]))
    head = {"morning": "Pre-market briefing", "close": "Closing briefing"}.get(kind, "Market briefing")
    return f"{head} ({datetime.now(IST):%a %d %b, %H:%M} IST)\n" + "\n".join("• " + x for x in lines) + \
        "\n\nNot financial advice — paper trading only."


# ------------------------------------------------------------------ background loop
def _check_once(now: datetime) -> None:
    d = _load()
    live = [a for a in d["alerts"] if not a.get("done")]
    want = {a["sym"] for a in live} | set(d["watch"])
    want = {s for s in want if not _indian(s) or nse_open(now)}
    today = now.date().isoformat()
    said = d.setdefault("said", {})
    for k in [k for k in said if not k.endswith(today)]:
        said.pop(k, None)
    changed = False

    if want:
        td = _desk()
        for sym in sorted(want):
            q = _quote(td, sym)
            if not q:
                continue
            px = float(q["price"])
            for a in live:
                if a["sym"] != sym:
                    continue
                hit = px >= a["price"] if a["dir"] == "above" else px <= a["price"]
                if hit:
                    a["done"], a["hit_at"], a["hit_price"] = True, now.isoformat(timespec="minutes"), px
                    changed = True
                    _say(f"Price alert: {_name(sym)} is at {_fmt(px)}, {a['dir']} your level {_fmt(a['price'])}"
                         + (f" ({a['note']})" if a.get("note") else "") + ".", "PRICE ALERT")
            if sym in d["watch"] and abs(q.get("change_pct") or 0) >= d["move_pct"]:
                key = f"move:{sym}:{today}"
                if key not in said:
                    said[key] = 1
                    changed = True
                    _say(f"Big move: {_name(sym)} is {q['change_pct']:+.2f}% today at {_fmt(px)}.", "BIG MOVE")

    if d["briefings"] and now.weekday() < 5:
        for kind, (h, m) in (("morning", MORNING), ("close", CLOSE)):
            key = f"brief:{kind}:{today}"
            if key not in said and (now.hour, now.minute) >= (h, m) and (now.hour * 60 + now.minute) - (h * 60 + m) <= 20:
                said[key] = 1
                changed = True
                try:
                    _say(briefing(kind), "MARKET BRIEFING")
                except Exception as e:
                    print(f"[MarketWatch] briefing failed: {e}")
    if changed:
        with _lock:
            fresh = _load()
            fresh["said"] = said
            done = {(a["sym"], a["dir"], a["price"]): a for a in d["alerts"] if a.get("done")}
            for a in fresh["alerts"]:
                k = (a["sym"], a["dir"], a["price"])
                if k in done and not a.get("done"):
                    a.update(done[k])
            _save(fresh)


def _loop() -> None:
    while True:
        try:
            _check_once(datetime.now(IST))
        except Exception as e:
            print(f"[MarketWatch] {e}")
        time.sleep(TICK)


def start(speak=None, player=None) -> None:
    """Called once by main.py. The loop is cheap: it only fetches prices when alerts or a watchlist exist."""
    if speak:
        _st["speak"] = speak
    if player is not None:
        _st["player"] = player
    if not _st["started"]:
        _st["started"] = True
        threading.Thread(target=_loop, daemon=True, name="market-watch").start()


# ------------------------------------------------------------------ the tool
def market_watch(parameters: dict, player=None, speak=None) -> str:
    start(speak, player)
    p = parameters or {}
    action = str(p.get("action") or "list").lower().strip()
    d = _load()

    if action in ("alert", "add_alert", "add"):
        price = p.get("price")
        if not p.get("symbol") or price is None:
            return "Which stock and which price for the alert?"
        td = _desk()
        sym = td.resolve(str(p["symbol"]))
        direction = str(p.get("direction") or "").lower()
        if direction not in ("above", "below"):
            q = _quote(td, sym)
            direction = "above" if (q and float(price) > float(q["price"])) else "below"
        a = {"sym": sym, "dir": direction, "price": float(price), "note": str(p.get("note") or "")[:80],
             "made": datetime.now(IST).isoformat(timespec="minutes")}
        with _lock:
            d = _load()
            d["alerts"].append(a)
            _save(d)
        when = "" if not _indian(sym) or nse_open() else " (NSE is closed now; I will check from the next open)"
        return f"Alert set: I will tell you when {_name(sym)} goes {direction} {_fmt(float(price))}{when}."

    if action in ("remove_alert", "delete_alert", "clear_alerts"):
        sym = None
        if p.get("symbol"):
            sym = _desk().resolve(str(p["symbol"]))
        with _lock:
            d = _load()
            before = len(d["alerts"])
            d["alerts"] = [a for a in d["alerts"] if sym and a["sym"] != sym] if action != "clear_alerts" or sym else []
            _save(d)
        return f"Removed {before - len(d['alerts'])} alert(s)."

    if action in ("watch", "add_watch"):
        syms = [s.strip() for s in str(p.get("symbols") or p.get("symbol") or "").split(",") if s.strip()]
        if not syms:
            return "Which stocks should I watch?"
        td = _desk()
        got = [td.resolve(s) for s in syms]
        with _lock:
            d = _load()
            d["watch"] = list(dict.fromkeys(d["watch"] + got))[:30]
            if p.get("move_pct"):
                d["move_pct"] = max(0.5, float(p["move_pct"]))
            _save(d)
        return (f"Watching {', '.join(_name(s) for s in got)}. I will speak up if one moves more than "
                f"{d['move_pct']:g}% in a day.")

    if action in ("unwatch", "remove_watch"):
        syms = [s.strip() for s in str(p.get("symbols") or p.get("symbol") or "").split(",") if s.strip()]
        td = _desk()
        drop = {td.resolve(s) for s in syms}
        with _lock:
            d = _load()
            d["watch"] = [s for s in d["watch"] if s not in drop] if drop else []
            _save(d)
        return "Watchlist updated: " + (", ".join(_name(s) for s in d["watch"]) or "empty") + "."

    if action in ("briefing", "brief", "now"):
        text = briefing("auto")
        if player is not None:
            try:
                player.show_content("MARKET BRIEFING", text)
            except Exception:
                pass
        return text

    if action in ("briefings", "auto_briefing"):
        on = p.get("on")
        on = True if on is None else (str(on).lower() not in ("false", "0", "off", "no"))
        with _lock:
            d = _load()
            d["briefings"] = on
            _save(d)
        return ("Automatic briefings on: 09:05 pre-open and 15:40 close, on weekdays." if on
                else "Automatic market briefings are off.")

    # list
    live = [a for a in d["alerts"] if not a.get("done")]
    hit = [a for a in d["alerts"] if a.get("done")][-5:]
    out = ["Armed alerts: " + ("; ".join(f"{_name(a['sym'])} {a['dir']} {_fmt(a['price'])}" for a in live) or "none"),
           "Watchlist: " + (", ".join(_name(s) for s in d["watch"]) or "empty") + f" (big move = {d['move_pct']:g}%)",
           "Auto briefings: " + ("on" if d["briefings"] else "off"),
           "NSE is " + ("open" if nse_open() else "closed") + " now."]
    if hit:
        out.append("Recently hit: " + "; ".join(f"{_name(a['sym'])} {a['dir']} {_fmt(a['price'])} at {a.get('hit_at','')}"
                                                 for a in hit))
    return "\n".join(out)


TOOL = {
    "name": "market_watch",
    "description": (
        "JARVIS watches the market in the background and speaks up (uses the user's Trading Desk; read-only, paper "
        "trading, not financial advice). action: alert (symbol + price [+ direction above/below, note]: spoken price "
        "alert), list (armed alerts and watchlist), remove_alert (symbol) | clear_alerts, watch (symbols comma-separated "
        "[+ move_pct]: speak once a day when one moves more than move_pct % — default 2), unwatch (symbols), briefing "
        "(market briefing now: NIFTY, SENSEX, US, crypto, watchlist), briefings (on true/false: automatic 09:05 "
        "pre-open and 15:40 close briefings on weekdays). Use this for 'X ke upar/neeche jaaye to batana', "
        "'nazar rakho', 'market briefing'."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "alert | list | remove_alert | clear_alerts | watch | unwatch | briefing | briefings"},
            "symbol": {"type": "STRING", "description": "Company name or symbol, e.g. Reliance, NIFTY, Bitcoin, AAPL"},
            "symbols": {"type": "STRING", "description": "For watch / unwatch: comma-separated names"},
            "price": {"type": "NUMBER", "description": "For alert: the price level"},
            "direction": {"type": "STRING", "description": "For alert: above or below (default: worked out from the current price)"},
            "note": {"type": "STRING", "description": "For alert: why (e.g. 'breakout', 'my stop-loss')"},
            "move_pct": {"type": "NUMBER", "description": "For watch: daily move in % that counts as big (default 2)"},
            "on": {"type": "BOOLEAN", "description": "For briefings: true = on, false = off"},
        },
        "required": ["action"],
    },
    "handler": market_watch,
}
