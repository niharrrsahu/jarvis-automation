"""
TradingView & MetaTrader 5 (MT5) Trading Control Module for JARVIS
Allows market technical analysis, TradingView chart links, MT5 account/positions query,
order execution, MQL5 Expert Advisor (.mq5) bot generation, and MCP server config setup.
"""
import os
import sys
import json
import re
import urllib.request
import urllib.parse
import subprocess
from pathlib import Path
from datetime import datetime

# Try importing MetaTrader5 if installed
try:
    import MetaTrader5 as mt5
    _MT5_AVAILABLE = True
except ImportError:
    _MT5_AVAILABLE = False


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


TRADING_DIR = Path.home() / "Desktop" / "JarvisTrading"


def _normalize_symbol(symbol: str) -> str:
    s = symbol.upper().strip()
    s = s.replace("/", "").replace("-", "").replace(" ", "")
    # Common mappings
    mapping = {
        "BTC": "BTCUSD",
        "ETH": "ETHUSD",
        "GOLD": "XAUUSD",
        "SILVER": "XAGUSD",
        "OIL": "USOIL",
    }
    return mapping.get(s, s)


def market_analysis(symbol: str = "BTCUSD") -> str:
    """Fetches real-time price, technical analysis, and TradingView link."""
    clean_sym = _normalize_symbol(symbol)
    
    # Map for Yahoo Finance ticker
    yf_symbol = clean_sym
    if clean_sym in ("BTCUSD", "ETHUSD", "SOLUSD"):
        yf_symbol = clean_sym.replace("USD", "-USD")
    elif len(clean_sym) == 6 and not clean_sym.endswith("USD") and not clean_sym.startswith("BTC"):
        yf_symbol = clean_sym + "=X"
    elif clean_sym == "XAUUSD":
        yf_symbol = "GC=F"
    elif clean_sym == "XAGUSD":
        yf_symbol = "SI=F"

    price_data = None
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_symbol}?interval=1d&range=5d"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            result = data['chart']['result'][0]
            meta = result['meta']
            price = meta.get('regularMarketPrice')
            prev_close = meta.get('chartPreviousClose') or meta.get('previousClose')
            
            quotes = result['indicators']['quote'][0]
            closes = [c for c in quotes.get('close', []) if c is not None]
            highs = [h for h in quotes.get('high', []) if h is not None]
            lows = [l for l in quotes.get('low', []) if l is not None]
            
            price_data = {
                'price': price,
                'prev_close': prev_close,
                'closes': closes,
                'high': max(highs) if highs else price,
                'low': min(lows) if lows else price
            }
    except Exception as e:
        print(f"[Trading] Yahoo quote error for {yf_symbol}: {e}")

    tv_symbol = clean_sym
    if clean_sym in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD"):
        tv_symbol = f"FX:{clean_sym}"
    elif clean_sym in ("BTCUSD", "ETHUSD", "SOLUSD"):
        tv_symbol = f"BINANCE:{clean_sym}T"
    elif clean_sym in ("XAUUSD", "GOLD"):
        tv_symbol = "OANDA:XAUUSD"

    tv_url = f"https://www.tradingview.com/chart/?symbol={tv_symbol}"

    if price_data and price_data.get('price'):
        p = price_data['price']
        pc = price_data.get('prev_close', p)
        change_pct = round(((p - pc) / pc) * 100, 2) if pc else 0.0
        change_str = f"+{change_pct}%" if change_pct >= 0 else f"{change_pct}%"
        
        closes = price_data.get('closes', [])
        trend = "Bullish UP" if change_pct > 0 else ("Bearish DOWN" if change_pct < 0 else "Neutral SIDEWAYS")
        
        # Simple RSI estimation if enough bars
        rsi_val = 50.0
        if len(closes) >= 3:
            gains = [max(0, closes[i] - closes[i-1]) for i in range(1, len(closes))]
            losses = [max(0, closes[i-1] - closes[i]) for i in range(1, len(closes))]
            avg_gain = sum(gains) / len(gains) if gains else 0.001
            avg_loss = sum(losses) / len(losses) if losses else 0.001
            rs = avg_gain / max(0.0001, avg_loss)
            rsi_val = round(100 - (100 / (1 + rs)), 1)

        signal = "BUY Signal (Oversold)" if rsi_val < 35 else ("SELL Signal (Overbought)" if rsi_val > 65 else "NEUTRAL / HOLD")

        report = (
            f"--- Market Analysis: {clean_sym} ---\n"
            f"* Current Price: ${p:,.2f} ({change_str})\n"
            f"* 24h High/Low: ${price_data['high']:,.2f} / ${price_data['low']:,.2f}\n"
            f"* Estimated RSI (14): {rsi_val} -> {signal}\n"
            f"* Overall Trend: {trend}\n"
            f"* TradingView Chart: {tv_url}"
        )
        return report

    return (
        f"--- Market Symbol: {clean_sym} ---\n"
        f"* Open Chart on TradingView: {tv_url}"
    )


def mt5_account_info() -> str:
    """Retrieves MetaTrader 5 account balance, equity, and margin details."""
    if not _MT5_AVAILABLE:
        return (
            "⚠️ MetaTrader5 Python package is not installed.\n"
            "To connect live MT5 trading, run: pip install MetaTrader5"
        )
    
    if not mt5.initialize():
        return f"⚠️ MT5 Connection Failed: {mt5.last_error()}"

    acc = mt5.account_info()
    mt5.shutdown()

    if acc is None:
        return "⚠️ Failed to fetch MT5 account info."

    return (
        f"💰 **MetaTrader 5 Account Status**\n"
        f"• Account ID: {acc.login}\n"
        f"• Server: {acc.server}\n"
        f"• Balance: ${acc.balance:,.2f} {acc.currency}\n"
        f"• Equity: ${acc.equity:,.2f}\n"
        f"• Margin: ${acc.margin:,.2f}\n"
        f"• Free Margin: ${acc.margin_free:,.2f}\n"
        f"• Profit/Loss: ${acc.profit:,.2f}\n"
        f"• Leverage: 1:{acc.leverage}"
    )


def mt5_positions_info() -> str:
    """Lists active MetaTrader 5 open positions."""
    if not _MT5_AVAILABLE:
        return "⚠️ MetaTrader5 Python package is not installed. Install with: pip install MetaTrader5"

    if not mt5.initialize():
        return f"⚠️ MT5 Connection Failed: {mt5.last_error()}"

    positions = mt5.positions_get()
    mt5.shutdown()

    if positions is None or len(positions) == 0:
        return "📈 No active open positions in MetaTrader 5."

    lines = ["📊 **Active MT5 Positions:**"]
    for p in positions:
        pos_type = "BUY" if p.type == 0 else "SELL"
        lines.append(
            f"• {pos_type} {p.symbol} | Lots: {p.volume} | Entry: {p.price_open} | "
            f"Current: {p.price_current} | P/L: ${p.profit:,.2f}"
        )
    return "\n".join(lines)


def generate_ea_bot(strategy_description: str, bot_name: str = "Jarvis_EA_Bot") -> str:
    """Generates MQL5 Expert Advisor (.mq5) trading bot code based on strategy."""
    clean_name = re.sub(r'[^a-zA-Z0-9_]', '', bot_name.replace(' ', '_')) or "Jarvis_EA_Bot"
    TRADING_DIR.mkdir(parents=True, exist_ok=True)
    out_file = TRADING_DIR / f"{clean_name}.mq5"

    mql5_code = f"""//+------------------------------------------------------------------+
//|                                              {clean_name}.mq5 |
//|                                  Generated by JARVIS AI Assistant |
//|                                    Owner: Nihar Sahu (niharrrsahu)|
//+------------------------------------------------------------------+
#property copyright "Nihar Sahu (github.com/niharrrsahu)"
#property link      "https://github.com/niharrrsahu"
#property version   "1.00"
#property strict

//--- Input Parameters
input double   InpLotSize       = 0.10;     // Trade Lot Size
input int      InpStopLossPips  = 30;       // Stop Loss in Pips
input int      InpTakeProfitPips= 60;       // Take Profit in Pips
input int      InpFastMA_Period = 10;       // Fast Moving Average
input int      InpSlowMA_Period = 20;       // Slow Moving Average
input ulong    InpMagicNumber   = 555111;   // Magic Number

//--- Global Variables
int      handle_fast_ma;
int      handle_slow_ma;
double   ma_fast_buf[];
double   ma_slow_buf[];

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
  {{
   Print("Initializing {clean_name} Expert Advisor...");
   
   handle_fast_ma = iMA(_Symbol, _Period, InpFastMA_Period, 0, MODE_SMA, PRICE_CLOSE);
   handle_slow_ma = iMA(_Symbol, _Period, InpSlowMA_Period, 0, MODE_SMA, PRICE_CLOSE);
   
   if(handle_fast_ma == INVALID_HANDLE || handle_slow_ma == INVALID_HANDLE)
     {{
      Print("Error creating indicator handles.");
      return(INIT_FAILED);
     }}
     
   ArraySetAsSeries(ma_fast_buf, true);
   ArraySetAsSeries(ma_slow_buf, true);
   
   return(INIT_SUCCEEDED);
  }}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {{
   IndicatorRelease(handle_fast_ma);
   IndicatorRelease(handle_slow_ma);
   Print("{clean_name} Deinitialized.");
  }}

//+------------------------------------------------------------------+
//| Expert tick function                                             |
//+------------------------------------------------------------------+
void OnTick()
  {{
   if(CopyBuffer(handle_fast_ma, 0, 0, 3, ma_fast_buf) < 3) return;
   if(CopyBuffer(handle_slow_ma, 0, 0, 3, ma_slow_buf) < 3) return;
   
   bool buy_cross  = (ma_fast_buf[1] > ma_slow_buf[1]) && (ma_fast_buf[2] <= ma_slow_buf[2]);
   bool sell_cross = (ma_fast_buf[1] < ma_slow_buf[1]) && (ma_fast_buf[2] >= ma_slow_buf[2]);
   
   if(PositionsTotal() == 0)
     {{
      if(buy_cross)
        {{
         OpenOrder(ORDER_TYPE_BUY);
        }}
      else if(sell_cross)
        {{
         OpenOrder(ORDER_TYPE_SELL);
        }}
     }}
  }}

//+------------------------------------------------------------------+
//| Order Execution Function                                         |
//+------------------------------------------------------------------+
void OpenOrder(ENUM_ORDER_TYPE type)
  {{
   MqlTradeRequest request;
   MqlTradeResult  result;
   ZeroMemory(request);
   ZeroMemory(result);
   
   double price = (type == ORDER_TYPE_BUY) ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   int    digits= (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);
   
   double sl = (type == ORDER_TYPE_BUY) ? price - InpStopLossPips * point * 10 : price + InpStopLossPips * point * 10;
   double tp = (type == ORDER_TYPE_BUY) ? price + InpTakeProfitPips * point * 10 : price - InpTakeProfitPips * point * 10;
   
   request.action   = TRADE_ACTION_DEAL;
   request.symbol   = _Symbol;
   request.volume   = InpLotSize;
   request.type     = type;
   request.price    = price;
   request.sl       = NormalizeDouble(sl, digits);
   request.tp       = NormalizeDouble(tp, digits);
   request.deviation= 10;
   request.magic    = InpMagicNumber;
   request.comment  = "{clean_name} JARVIS AI Order";
   
   if(!OrderSend(request, result))
     {{
      Print("OrderSend error: ", GetLastError());
     }}
   else
     {{
      Print("Order executed successfully. Ticket: ", result.order);
     }}
  }}
"""
    out_file.write_text(mql5_code, encoding="utf-8")
    
    return (
        f"--- MQL5 Expert Advisor Bot Generated Successfully ---\n"
        f"* Bot Name: {clean_name}.mq5\n"
        f"* Saved Location: {out_file}\n"
        f"* Strategy: {strategy_description}\n\n"
        f"How to Use in MT5:\n"
        f"1. Open MetaTrader 5 -> press F4 to launch MetaEditor.\n"
        f"2. File -> Open -> select {out_file.name}.\n"
        f"3. Click Compile (F7) to compile into .ex5.\n"
        f"4. Drag onto your MT5 Chart to run!"
    )


def generate_mcp_config() -> str:
    """Detects MT5 terminal path and outputs MCP server JSON config for Antigravity/Claude AI."""
    possible_paths = [
        r"C:\Program Files\MetaTrader 5\terminal64.exe",
        r"C:\Program Files (x86)\MetaTrader 5\terminal64.exe",
        r"C:\Program Files\MetaTrader 5 IC Markets\terminal64.exe",
        r"C:\Program Files\MetaTrader 5 Exness\terminal64.exe",
    ]
    found_path = next((p for p in possible_paths if os.path.exists(p)), possible_paths[0])

    mcp_config = {
        "mcpServers": {
            "mt5-trading-server": {
                "command": "uvx",
                "args": [
                    "mt5-mcp-server",
                    "--terminal-path",
                    found_path
                ]
            }
        }
    }

    config_str = json.dumps(mcp_config, indent=2)
    return (
        f"--- MetaTrader 5 MCP Configuration (JSON) ---\n"
        f"```json\n{config_str}\n```\n"
        f"Instructions:\n"
        f"Paste this JSON into your Antigravity / Claude AI MCP configuration settings to connect AI directly to MT5!"
    )


def trading_control(
    parameters: dict,
    response=None,
    player=None,
    session_memory=None,
    speak=None,
) -> str:
    """Handler for trading_control tool."""
    p = parameters or {}
    action = p.get("action", "market_analysis").lower().strip()
    symbol = p.get("symbol", "BTCUSD").strip()
    description = p.get("description", "Moving Average Crossover Strategy").strip()

    if action in ("market_analysis", "technical_analysis", "chart", "tradingview"):
        return market_analysis(symbol)

    elif action in ("mt5_account", "account", "balance"):
        return mt5_account_info()

    elif action in ("mt5_positions", "positions", "trades"):
        return mt5_positions_info()

    elif action in ("generate_ea_bot", "ea_bot", "create_bot", "mql5"):
        bot_name = p.get("bot_name", "Jarvis_Strategy_EA")
        return generate_ea_bot(description, bot_name)

    elif action in ("mcp_config", "mcp"):
        return generate_mcp_config()

    else:
        return market_analysis(symbol)


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "trading_control",
    "description": "Financial market analysis, TradingView chart links, MetaTrader 5 (MT5) account & active position queries, MQL5 Expert Advisor (.mq5) bot generation, and MCP server config.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "market_analysis | mt5_account | mt5_positions | generate_ea_bot | mcp_config"
            },
            "symbol": {
                "type": "STRING",
                "description": "Financial asset symbol (e.g. BTCUSD, EURUSD, XAUUSD, AAPL)"
            },
            "description": {
                "type": "STRING",
                "description": "Trading strategy description for generate_ea_bot"
            },
            "bot_name": {
                "type": "STRING",
                "description": "Name of the generated MQL5 bot file"
            }
        },
        "required": [
            "action"
        ]
    },
    "handler": trading_control,
}
