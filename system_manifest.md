# 🧠 NIHAR'S AI SYSTEM (JARVIS PRO) - A TO Z SYSTEM MANIFEST

---

## 📌 1. Identity & Ownership
- **Assistant Name**: NIHAR AI / JARVIS Pro
- **Owner & Creator**: **Nihar Sahu** ([github.com/niharrrsahu](https://github.com/niharrrsahu))
- **Primary Objective**: Serve Nihar Sahu with top-priority execution across full-stack software development, web QA testing, TradingView/MT5 financial trading, and desktop OS automation.

---

## 🚀 2. Core Architecture & AI Engine
- **Voice & Live Audio Stream**: Powered by **Gemini 3.1 Flash Live** (`gemini-3.1-flash-live-preview`) with real-time audio I/O and reactive HUD visualizer.
- **Action & Reasoning Engine**: Powered by **Gemini 3.6 Flash** (`gemini-3.6-flash`) for zero-error tool routing and speed.
- **Wake Word Engine**: Local, offline `"Hey Jarvis"` detection via `openwakeword`.
- **UI Interface**: Custom PyQt6 reactive HUD with real-time audio waveform, system monitor, and dark cyberpunk aesthetic.

---

## ⚡ 3. Complete A to Z Capabilities (What It CAN Do)

### A. Full-Stack Software Engineering (`actions/dev_agent.py` & `code_helper.py`)
- **Multi-File Project Scaffolding**: Plans, designs, and builds large applications (React, Next.js, Node.js, Python, FastAPI, HTML/CSS/JS) in `Desktop/JarvisProjects/`.
- **Dependency & Build Management**: Generates `package.json` / `requirements.txt`, runs `npm install` / `pip install`, and automatically opens VSCode.
- **Self-Healing Code Fixer**: Catches syntax, import, and runtime errors, auto-installing missing packages and refactoring code up to 5 attempts.

### B. Web Automation & Site QA Testing (`actions/browser_control.py`)
- **Automated Web QA Auditing**: Crawls any website (local `localhost` or live URLs), verifies links, tests buttons, fills forms, checks responsive viewports, and outputs structured QA Audit Reports.
- **Bulletproof Auto-Recovery**: If Playwright context closes or browser crashes, automatically falls back to system browser (`webbrowser.open`) with zero crash log errors.

### C. TradingView & MetaTrader 5 (MT5) Trading Suite (`actions/trading_control.py`)
- **Real-Time Technical Analysis**: Fetches live quotes for Crypto (BTC, ETH), Forex (EURUSD, GBPUSD), Commodities (Gold/XAUUSD), and Stocks. Calculates 14-period RSI, trend bias, and 24h ranges.
- **TradingView Integration**: Generates direct TradingView chart links.
- **MT5 Live Tracking**: Connects to MT5 Python API for balance, equity, margin, free margin, leverage, P/L, and open positions.
- **MQL5 Expert Advisor (.mq5) Generator**: Creates compilable `.mq5` trading bot code (MA Crossover, RSI Reversal, Trailing Stop) saved directly to `Desktop/JarvisTrading/`.
- **MT5 MCP Configuration**: Auto-detects `terminal64.exe` and outputs MCP JSON server configuration for Antigravity / Claude AI.

### D. Smooth Cursor & Desktop Automation (`actions/computer_control.py` & `desktop.py`)
- **Smooth Cursor Easing**: Uses quadratic easing (`pyautogui.easeInOutQuad`) for smooth human-like mouse movement.
- **Visual Target Detection (`screen_find`)**: Screenshot analysis with Gemini vision to pinpoint UI element coordinates.
- **Keyboard & Shortcut Control**: Hotkeys, typing, field clearing, window focusing, drag-and-drop.

### E. System Telemetry & Control (`actions/computer_settings.py` & `system_monitor.py`)
- Single-command OS volume, brightness, WiFi, and power controls.
- CPU, RAM, GPU, and Temperature monitoring with desktop alerts.

### F. Persistent Long-Term Memory (`memory/memory_manager.py`)
- **Deep Session History**: Stores Nihar's identity, projects, preferences, and up to **50 session summaries** in `memory/long_term.json`.
- **Local Keyword Search (`recall_memory`)**: Instant local search across all stored facts.

### G. Reversible Undo Engine (`core/undo.py`)
- Journaled undo stack capable of reversing file moves, renames, writes, and setting adjustments on command (*"undo that"*).

---

## 🚫 4. Current Boundaries & Limitations (What It CANNOT Do)

1. **Bypassing 2FA / CAPTCHA**: Cannot automatically bypass 2FA authentication or solve complex CAPTCHAs without Nihar's manual input.
2. **Physical Hardware Operations**: Cannot perform physical hardware repairs or real-world tasks outside the laptop.
3. **Irreversible OS Power Actions**: Power actions (Shutdown, Restart, Toggle WiFi) require an explicit user button click on the HUD confirmation popup before executing.

---

## 🔮 5. Future Improvement Roadmap

1. **Local LLM Offline Fallback**: Integration with Ollama / Llama 3 for 100% offline text generation when internet is disconnected.
2. **Multi-Agent Swarm**: Multi-agent developer collaboration for enterprise mega-codebases.
3. **Voice Emotion Adaptation**: Dynamic HUD soundboard effects and vocal emotion tuning.
