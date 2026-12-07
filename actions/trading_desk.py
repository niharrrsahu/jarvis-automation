"""
Trading Desk link — JARVIS talks to Nihar Sahu's AI Trading Desk app (real market data, paper trading only).

"Jarvis, Reliance ka analysis batao", "what is NIFTY doing", "scan Indian stocks", "open the desk on TCS".
Day Trader pack: "Reliance ka trade plan, 1 lakh capital, 1% risk", "position size 1500 entry 1470 stop",
"Nifty pe breakout strategy ka time machine backtest", "pre-market prep", "watchlist ki news".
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
    from core.platform_utils import venv_python, hidden_popen_kwargs
    py = venv_python(DESK_DIR)                      # .venv/Scripts/python.exe on Windows, .venv/bin/python elsewhere
    if not (DESK_DIR / "web" / "server.py").exists():
        raise RuntimeError(f"Trading Desk not found in {DESK_DIR}.")
    subprocess.Popen([str(py), "web/server.py", "--no-browser"], cwd=str(DESK_DIR),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **hidden_popen_kwargs())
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


WATCH = ["^NSEI", "^NSEBANK", "RELIANCE.NS", "HDFCBANK.NS", "ICICIBANK.NS", "TCS.NS", "INFY.NS", "SBIN.NS"]
NOTE = " Research / paper trading only, not financial advice."


def _qs(**kw) -> str:
    return urllib.parse.urlencode({k: v for k, v in kw.items() if v not in (None, "")})


def _show(player, title: str, text: str) -> None:
    if player:
        try:
            player.show_content(title, text)
        except Exception:
            pass


def _watch(parameters: dict) -> str:
    raw = str(parameters.get("symbols") or "").strip()
    if not raw:
        return ",".join(WATCH)
    return ",".join(resolve(x) for x in raw.replace(" and ", ",").split(",") if x.strip())


def _day_trader(action: str, parameters: dict, player) -> str:
    cap = parameters.get("capital") or 100000
    risk = parameters.get("risk_pct") or 1
    iv = str(parameters.get("interval") or "1d")
    fo = 1 if parameters.get("fo") else 0
    if action == "size":
        d = _get("/api/dt/size?" + _qs(capital=cap, risk_pct=risk, entry=parameters.get("entry"),
                                       stop=parameters.get("stop"), lot=parameters.get("lot")), 30)
        msg = (f"With {_n(d['capital'], 0)} capital and {d['risk_pct']}% risk you can lose {_n(d['risk_budget'], 0)} on this trade: "
               f"buy {d['qty']}" + (f" ({d['lots']} lots)" if d.get("lots") is not None else "") +
               f", value {_n(d['value'], 0)}, loss if the stop hits {_n(d['loss_if_stopped'], 0)}.")
        return msg + (" " + d["warning"] if d.get("warning") else "") + NOTE
    if action in ("signal", "plan"):
        t = resolve(parameters.get("symbol"))
        d = _get("/api/dt/plan?" + _qs(ticker=t, interval=iv, capital=cap, risk_pct=risk, fo=fo,
                                       side=parameters.get("side") or "auto"), 120)
        S, P, Z, K = d["signal"], d["plan"], d["size"], d["risk"]
        msg = f"{t} ({iv}): {S['verdict']}, score {S['score']} of {S['max_score']}."
        if action == "plan":
            msg += (f" Plan {P['side']}: entry {_n(P['entry'])}, stop {_n(P['stop'])}, targets "
                    + ", ".join(f"{x['r']}R {_n(x['price'])}" for x in P["targets"]) +
                    f". Size {Z['qty']}" + (f" ({Z['lots']} lots)" if Z.get("lots") is not None else "") +
                    f", loss if stopped {_n(Z['loss_if_stopped'], 0)}. Your rules: {K['verdict']}.")
            if Z.get("warning"):
                msg += " " + Z["warning"]
        _show(player, f"DAY TRADER — {t}", msg + "\n\n" + "\n".join(f"{'+' if c['vote'] > 0 else '-' if c['vote'] < 0 else '0'} "
                                                                   f"{c['check']}: {c['why']}" for c in S["checks"]) +
              ("\n\nRisk check:\n" + "\n".join(f"{'OK ' if r['ok'] else 'NO '} {r['rule']}: {r['detail']}" for r in K["rules"])
               if action == "plan" else ""))
        return msg + NOTE
    if action in ("backtest", "time_machine", "timemachine"):
        t = resolve(parameters.get("symbol"))
        strat = str(parameters.get("strategy") or "trend_pullback").lower().replace(" ", "_")
        d = _get("/api/dt/timemachine?" + _qs(ticker=t, interval=iv, strategy=strat, bars=parameters.get("bars") or 10000), 240)
        msg = (f"Time Machine on {t}, {d['strategy']}, {d['bars_replayed']} candles from {d['from']} to {d['to']}: "
               f"{d['trades']} trades, win rate {_n(d.get('win_rate_pct'), 1)}%, profit factor {_n(d.get('profit_factor'))}, "
               f"expectancy {_n(d.get('expectancy_pct'), 2)}% per trade, max drawdown {_n(d.get('max_dd_pct'), 1)}%, "
               f"total {_n(d.get('total_return_pct'), 1)}% vs buy-and-hold {_n(d.get('bh_return_pct'), 1)}%. Verdict: {d['verdict']}.")
        return msg + " Past results do not promise future results." + NOTE
    if action == "prep":
        d = _get("/api/dt/prep?" + _qs(tickers=_watch(parameters), interval=iv, capital=cap, risk_pct=risk, fo=fo), 240)
        rows = d.get("rows") or []
        setups = [r for r in rows if r.get("side") in ("long", "short")]
        lines = [f"{r['ticker']:<14} {r.get('verdict', r.get('error', ''))[:60]}"
                 + (f"  stop {_n(r.get('stop'))}  1R {_n(r.get('t1'))}  qty {r.get('qty')}" if r.get("stop") else "") for r in rows]
        _show(player, "PRE-MARKET PREP", "\n".join(lines))
        if not setups:
            return f"Pre-market prep on {len(rows)} symbols: no clean setup today; all signals are mixed. Sitting out is a position too." + NOTE
        return (f"Pre-market prep on {len(rows)} symbols. Setups: " + "; ".join(
            f"{r['ticker']} {r['side']} (stop {_n(r.get('stop'))}, first target {_n(r.get('t1'))}, qty {r.get('qty')})" for r in setups[:5])
            + ". The full sheet is on screen." + NOTE)
    if action == "news":
        d = _get("/api/dt/news?" + _qs(tickers=_watch(parameters)), 120)
        items = d.get("items") or []
        if not items:
            return "No fresh news for those symbols right now."
        _show(player, "WATCHLIST NEWS", "\n".join(f"[{n['for']}] {n['title']} — {n['source']}" for n in items[:20]))
        return "Latest: " + "; ".join(f"{n['for']}: {n['title']}" for n in items[:5]) + "."
    raise ValueError(f"Unknown action {action}.")


def trading_desk(parameters: dict, player=None) -> str:
    action = str(parameters.get("action") or "analyze").lower().strip()
    try:
        ensure_desk()
        if action in ("signal", "plan", "size", "backtest", "time_machine", "timemachine", "prep", "news"):
            return _day_trader(action, parameters, player)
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
        "market: NIFTY 50 breadth. open: open the desk in the browser. DAY TRADER tools: signal (long/short/no trade "
        "with reasons), plan (signal + stop-loss + 1R/2R/3R targets + position size + the user's risk rules; capital, "
        "risk_pct, fo for F&O lots, interval 1d/1h/15m/5m), size (position size from entry and stop), time_machine "
        "(backtest a strategy on up to 10,000 past candles: trend_pullback, breakout, ema_cross, rsi_reversal, "
        "macd_momentum), prep (pre-market sheet for a watchlist), news (watchlist headlines). Prefer this over web "
        "search for Indian and US stock questions. Always mention it is not financial advice."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "analyze (default) | quote | scan | market | open | signal | plan | size | time_machine | prep | news"},
            "symbol": {"type": "STRING", "description": "Company name or symbol, e.g. Reliance, RELIANCE.NS, NIFTY, AAPL"},
            "market": {"type": "STRING", "description": "For scan: india or us"},
            "symbols": {"type": "STRING", "description": "For prep / news: comma-separated names or symbols (default: NIFTY, BANKNIFTY and big Indian stocks)"},
            "capital": {"type": "NUMBER", "description": "Trading capital in rupees / dollars (default 100000)"},
            "risk_pct": {"type": "NUMBER", "description": "Risk per trade in % of capital (default 1)"},
            "entry": {"type": "NUMBER", "description": "For size: entry price"},
            "stop": {"type": "NUMBER", "description": "For size: stop-loss price"},
            "lot": {"type": "INTEGER", "description": "For size: F&O lot size, if trading futures/options"},
            "fo": {"type": "BOOLEAN", "description": "For plan / prep: size in F&O lots"},
            "side": {"type": "STRING", "description": "For plan: auto (default), long or short"},
            "interval": {"type": "STRING", "description": "Candles: 1d (default), 1h, 15m or 5m"},
            "strategy": {"type": "STRING", "description": "For time_machine: trend_pullback | breakout | ema_cross | rsi_reversal | macd_momentum"},
            "bars": {"type": "INTEGER", "description": "For time_machine: candles to replay, 300 to 10000 (default 10000)"},
        },
    },
    "handler": trading_desk,
}
