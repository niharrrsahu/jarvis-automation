# JARVIS — yeh kaise chalta hai (Claude ke bina bhi)

Yeh guide Nihar Sahu ke liye hai: JARVIS kis cheez pe chalta hai, kya apne aap hota hai, aur kuch toote to
khud kaise theek karein. **JARVIS ko chalne ke liye Claude ki zaroorat nahi hai.** Uska dimaag Google
Gemini (free API key) hai, aur internet na ho to laptop pe hi free local AI (Ollama) chalta hai.

## 1. Kis cheez pe chalta hai

| Hissa | Online | Offline (internet band) | Kharcha |
|---|---|---|---|
| Dimaag + awaaz | Gemini Live (`config/api_keys.json` mein key) | Ollama `qwen3:8b` (GPU) | Free |
| Sunna (mic) | Gemini | faster-whisper `large-v3-turbo` (GPU) | Free |
| Bolna | Gemini voice | Piper: Alan (English), Pratham (Hindi) | Free |
| Web kaam | JARVIS Link Chrome extension (aapka Chrome) | — | Free |
| Trading | Aapka Trading Desk (`Documents\Projects\ai-trading-desk`) | Laptop wala desk | Free |

Gemini key kabhi band ho jaye: https://aistudio.google.com/apikey se nayi free key banao →
JARVIS khulte hi setup screen pe daalo (ya `config/api_keys.json` mein `gemini_api_key`).

## 2. Kya apne aap hota hai

* **Internet gaya → offline mode**, internet aaya → wapas Gemini. Kuch dabana nahi padta.
* **Market watch:** price alerts, 2%+ moves, 09:05 aur 15:40 briefing (weekdays) — bolkar batata hai.
* **Screen time** aur 90 min break reminder.
* **Screen watch** (agar "always on" bola) — password / bank / OTP window pe khud ruk jata hai.
* **Windows ke saath shuru:** JARVIS → ⚙ Settings → **AUTO-START: ON** (ek baar dabao, phir har login pe khud khulega).
* **Wake word:** ⚙ → WAKE WORD → "Hey Jarvis" bolne tak soya rehta hai.

## 3. Chalana

* Windows: Desktop pe **J.A.R.V.I.S** icon, ya `run.bat`.
* macOS: `run.command` double-click. Linux: `sh run.sh`.
* Pehli baar kisi naye laptop pe: `python setup.py` (sirf us OS ki cheezein install karta hai).

## 4. Kuch toote to (bina Claude ke)

| Dikkat | Kya karo |
|---|---|
| JARVIS jawab nahi deta | Internet check; Gemini key valid hai? (`config/api_keys.json`) — nayi key daalo |
| "ModuleNotFoundError" | `pip install -r requirements.txt` |
| Offline mode nahi aata | Ollama install hai? `ollama list` mein `qwen3:8b` dikhna chahiye; na ho to `ollama pull qwen3:8b` |
| Whisper GPU pe nahi | `pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"` (bina iske CPU pe chalega, thoda slow) |
| Chrome wala kaam nahi hota | `chrome://extensions` → JARVIS Link → reload |
| Esc se nahi rukta | Esc sirf tab kaam karta hai jab JARVIS bol raha ho (jaan-boojh kar) |
| Kuch bigad gaya update ke baad | GitHub Desktop → History → us commit pe right-click → *Revert* |

## 5. Naya feature / badlav (kisi bhi AI ya khud)

* Naya skill: JARVIS ko bolo "naya skill banao jo …" (skill forge) — safety check ke baad khud install.
* Ya `actions/` mein ek `.py` file banao jismein `TOOL = {...}` ho (dekho `actions/open_app.py`) — JARVIS khud load karta hai.
* Commit + push: GitHub Desktop → Commit → Push origin.
* Koi bhi free AI (Gemini, ChatGPT, Copilot) se madad lo — `readme.md` aur yeh file saath mein do.

## 6. Kabhi commit mat karna

`config/api_keys.json`, `memory/`, `models/` — yeh `.gitignore` mein hain. Inmein aapki keys, yaadein
aur bade model files hain; GitHub pe nahi jaane chahiye.
