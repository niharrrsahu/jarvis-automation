"""
Offline mode — JARVIS keeps working with no internet (Nihar Sahu). Everything here is free and runs on this laptop.

  Brain : Ollama + Qwen3 8B on the GPU (tool calling: open apps, files, settings, memory, reminders ...)
  Ears  : faster-whisper (Whisper "small", Hindi / English / Hinglish, on this PC)
  Voice : Piper neural voices: "Alan" (British English) and "Pratham" (Hindi, for Devanagari text), with Windows'
          own voice as a fallback

main.py switches to this mode by itself when the internet goes, and back to Gemini Live when it returns.
Same tools, same safety: the HUD CONFIRM gate and the password / OTP rules still apply.
"""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parent.parent
OLLAMA_URL = "http://127.0.0.1:11434"
MODEL = os.environ.get("JARVIS_OFFLINE_MODEL", "qwen3:8b")
WHISPER = os.environ.get("JARVIS_WHISPER_MODEL", "auto")      # auto = large-v3-turbo on the GPU, small on the CPU
PIPER_VOICE = BASE / "models" / "piper" / "en_GB-alan-medium.onnx"
PIPER_HINDI = BASE / "models" / "piper" / "hi_IN-pratham-medium.onnx"
DEVANAGARI = re.compile(r"[ऀ-ॿ]")
RATE = 16000


# ── internet check ───────────────────────────────────────────────────────────
def internet_ok(timeout: float = 3.0) -> bool:
    for host in ("generativelanguage.googleapis.com", "www.google.com"):
        try:
            with socket.create_connection((host, 443), timeout=timeout):
                return True
        except OSError:
            continue
    return False


# ── brain (Ollama) ───────────────────────────────────────────────────────────
def _ollama_exe() -> str | None:
    p = shutil.which("ollama")
    if p:
        return p
    for c in (Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",   # Windows
              Path("/Applications/Ollama.app/Contents/Resources/ollama"),                     # macOS app
              Path("/usr/local/bin/ollama"), Path("/opt/homebrew/bin/ollama"), Path("/usr/bin/ollama")):
        if c.exists():
            return str(c)
    return None


def _http(method: str, path: str, body: dict | None = None, timeout: float = 300):
    import urllib.request
    req = urllib.request.Request(OLLAMA_URL + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def ollama_up() -> bool:
    try:
        _http("GET", "/api/tags", timeout=2)
        return True
    except Exception:
        return False


def ensure_ollama() -> bool:
    if ollama_up():
        return True
    exe = _ollama_exe()
    if not exe:
        return False
    from core.platform_utils import hidden_popen_kwargs
    subprocess.Popen([exe, "serve"], **hidden_popen_kwargs(),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        if ollama_up():
            return True
        time.sleep(0.5)
    return False


def model_ready() -> bool:
    try:
        names = [m.get("name", "") for m in _http("GET", "/api/tags", timeout=3).get("models", [])]
        return any(n == MODEL or n.split(":")[0] == MODEL.split(":")[0] and MODEL in n for n in names) or MODEL in names
    except Exception:
        return False


def available() -> tuple[bool, str]:
    """Can offline mode run? (True, '') or (False, reason)."""
    if not ensure_ollama():
        return False, "Ollama is not installed"
    if not model_ready():
        return False, f"the offline model {MODEL} is not downloaded (run: ollama pull {MODEL})"
    return True, ""


def _fix_schema(s):
    """Gemini declarations use OBJECT/STRING; Ollama wants JSON Schema (object/string)."""
    if isinstance(s, dict):
        out = {}
        for k, v in s.items():
            if k == "type" and isinstance(v, str):
                out[k] = v.lower()
            else:
                out[k] = _fix_schema(v)
        return out
    if isinstance(s, list):
        return [_fix_schema(x) for x in s]
    return s


def to_ollama_tools(declarations: list) -> list:
    tools = []
    for d in declarations:
        try:
            params = _fix_schema(d.get("parameters") or {"type": "object", "properties": {}})
            params.setdefault("type", "object")
            tools.append({"type": "function", "function": {
                "name": d["name"], "description": str(d.get("description", ""))[:600], "parameters": params}})
        except Exception:
            continue
    return tools


def chat(messages: list, tools: list | None = None) -> dict:
    body = {"model": MODEL, "messages": messages, "stream": False, "think": False,
            "keep_alive": "30m", "options": {"temperature": 0.4, "num_ctx": 8192}}
    if tools:
        body["tools"] = tools
    try:
        return _http("POST", "/api/chat", body)["message"]
    except Exception as e:
        if "think" in str(e).lower():            # older Ollama without the "think" switch
            body.pop("think", None)
            return _http("POST", "/api/chat", body)["message"]
        raise


def clean_reply(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    text = re.sub(r"[*#`_>]+", "", text)
    return text.strip()


# ── voice (Piper, fallback Windows voice) ────────────────────────────────────
class Voice:
    def __init__(self, output_device=None):
        self.dev = output_device
        self.piper = None
        self.hindi = None
        self._stop = threading.Event()
        self.speaking = False
        try:
            try:
                from piper_tts import PiperVoice
            except ImportError:
                from piper import PiperVoice
            if PIPER_VOICE.exists():
                self.piper = PiperVoice.load(str(PIPER_VOICE))
            if PIPER_HINDI.exists():
                self.hindi = PiperVoice.load(str(PIPER_HINDI))
        except Exception as e:
            print(f"[Offline] Piper voice not available ({e}); using the Windows voice")

    def _piper_audio(self, text: str):
        v = self.hindi if (self.hindi is not None and DEVANAGARI.search(text)) else self.piper
        if hasattr(v, "synthesize") and not hasattr(v, "synthesize_stream_raw"):
            chunks, rate = [], 22050
            for c in v.synthesize(text):                  # piper-tts 1.3+
                chunks.append(c.audio_int16_array)
                rate = c.sample_rate
            return (np.concatenate(chunks) if chunks else np.zeros(0, np.int16)), rate
        raw = b"".join(v.synthesize_stream_raw(text))      # older piper-tts
        return np.frombuffer(raw, dtype=np.int16), v.config.sample_rate

    def say(self, text: str) -> None:
        text = clean_reply(text)
        if not text:
            return
        self._stop.clear()
        self.speaking = True
        try:
            if self.piper is not None:
                import sounddevice as sd
                for part in re.split(r"(?<=[.!?।])\s+", text):
                    if self._stop.is_set() or not part.strip():
                        continue
                    audio, rate = self._piper_audio(part)
                    sd.play(audio, rate, device=self.dev)
                    while sd.get_stream().active:
                        if self._stop.is_set():
                            sd.stop()
                            break
                        time.sleep(0.05)
            else:
                import pyttsx3
                eng = pyttsx3.init()
                eng.say(text)
                eng.runAndWait()
        except Exception as e:
            print(f"[Offline] voice failed: {e}")
        finally:
            self.speaking = False

    def stop(self) -> None:
        self._stop.set()


# ── ears (Whisper) ───────────────────────────────────────────────────────────
_DLL_DIRS_ADDED = False


def _add_cuda_dlls():
    """pip's nvidia-cublas-cu12 / nvidia-cudnn-cu12 ship their DLLs inside site-packages; Windows only finds them
    once their folders are registered (and on PATH, which ctranslate2 also reads)."""
    global _DLL_DIRS_ADDED
    if _DLL_DIRS_ADDED or os.name != "nt":
        return
    _DLL_DIRS_ADDED = True
    import site, sys
    roots = list(site.getsitepackages()) + [site.getusersitepackages(), str(Path(sys.prefix) / "Lib" / "site-packages")]
    for root in dict.fromkeys(roots):
        for lib in ("cublas", "cudnn", "cuda_runtime", "cuda_nvrtc"):
            d = Path(root) / "nvidia" / lib / "bin"
            if d.is_dir():
                try:
                    os.add_dll_directory(str(d))
                except OSError:
                    pass
                os.environ["PATH"] = str(d) + os.pathsep + os.environ.get("PATH", "")


def load_whisper(size: str = WHISPER):
    """faster-whisper on the GPU (float16) when CUDA works, else on the CPU (int8)."""
    from faster_whisper import WhisperModel
    _add_cuda_dlls()
    gpu_size = "large-v3-turbo" if size == "auto" else size
    cpu_size = "small" if size == "auto" else size
    try:
        m = WhisperModel(gpu_size, device="cuda", compute_type="float16")
        m.transcribe(np.zeros(RATE, np.float32))
        print(f"[Whisper] '{gpu_size}' on GPU")
        return m
    except Exception as e:
        print(f"[Whisper] GPU not usable ({str(e)[:80]}); '{cpu_size}' on CPU")
        return WhisperModel(cpu_size, device="cpu", compute_type="int8")


class Ears:
    """Listens on the mic, cuts speech by loudness, writes text into `out` (a queue)."""

    def __init__(self, out: "queue.Queue[str]", input_device=None, is_blocked=lambda: False):
        self.out = out
        self.dev = input_device
        self.is_blocked = is_blocked
        self._run = threading.Event()
        self.model = None

    def _load(self):
        self.model = load_whisper(WHISPER)

    def start(self):
        self._run.set()
        threading.Thread(target=self._loop, daemon=True, name="offline-ears").start()

    def stop(self):
        self._run.clear()

    def _loop(self):
        import sounddevice as sd
        try:
            self._load()
        except Exception as e:
            print(f"[Offline] Whisper unavailable: {e}")
            return
        frames: "queue.Queue[np.ndarray]" = queue.Queue()
        block = int(RATE * 0.03)
        with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=block, device=self.dev,
                            callback=lambda d, *_: frames.put(d[:, 0].copy())):
            noise, speech, silent, talking = 0.006, [], 0, False
            while self._run.is_set():
                try:
                    f = frames.get(timeout=0.5)
                except queue.Empty:
                    continue
                if self.is_blocked():
                    speech, silent, talking = [], 0, False
                    continue
                rms = float(np.sqrt(np.mean(f * f)) + 1e-9)
                if not talking:
                    noise = 0.97 * noise + 0.03 * min(rms, 0.05)
                    if rms > max(0.015, noise * 3):
                        talking, speech, silent = True, [f], 0
                    continue
                speech.append(f)
                silent = silent + 1 if rms < max(0.012, noise * 2) else 0
                if silent > 27 or len(speech) > 500:           # ~0.8 s quiet, or 15 s max
                    audio = np.concatenate(speech)
                    talking, speech = False, []
                    if len(audio) < RATE * 0.4:
                        continue
                    try:
                        segs, _ = self.model.transcribe(audio, beam_size=1, vad_filter=True)
                        text = " ".join(s.text for s in segs).strip()
                    except Exception as e:
                        print(f"[Offline] transcribe failed: {e}")
                        continue
                    if len(re.sub(r"\W", "", text)) >= 2:
                        self.out.put(text)
