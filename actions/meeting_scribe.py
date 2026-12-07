"""
Meeting scribe — records a meeting / class / call from the mic, writes it down on this laptop and summarizes it
(Nihar Sahu). Idea from Ultron's meeting scribe; written fresh for JARVIS.

  "Jarvis, meeting record karo"  -> starts recording (HUD timeline shows it)
  "Jarvis, meeting band karo"    -> stops, transcribes with Whisper (offline, Hindi/English), summarizes
                                    (Gemini online, Qwen on Ollama offline) and saves Documents/JARVIS Meetings/*.md

The recording never leaves the laptop except the text sent to Gemini for the summary when online.
"""
from __future__ import annotations

import json
import threading
import time
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

RATE = 16000
OUT = Path.home() / "Documents" / "JARVIS Meetings"
_state: dict = {"rec": None}


class _Rec:
    def __init__(self, title: str):
        self.title = title or "Meeting"
        self.start = datetime.now()
        self.chunks: list[np.ndarray] = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True, name="meeting-scribe")
        self.error = ""

    def _run(self):
        import sounddevice as sd
        try:
            from memory.config_manager import get_input_device
            from core import audio_devices
            dev = audio_devices.resolve(get_input_device(), "input")
        except Exception:
            dev = None
        try:
            with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", device=dev,
                                callback=lambda d, *_: self.chunks.append(d[:, 0].copy())):
                while not self.stop.is_set():
                    time.sleep(0.2)
        except Exception as e:
            self.error = str(e)


def _summarize(text: str, title: str) -> str:
    prompt = ("Summarize this meeting transcript for Nihar. Give: 1) a 3-line summary, 2) key points, "
              "3) decisions, 4) action items with owner and date if said. Same language mix as the transcript. "
              f"Title: {title}\n\nTRANSCRIPT:\n{text[:60000]}")
    try:
        from core import offline_mode
        if offline_mode.internet_ok():
            from google import genai
            cfg = Path(__file__).resolve().parent.parent / "config" / "api_keys.json"
            key = json.loads(cfg.read_text(encoding="utf-8"))["gemini_api_key"]
            r = genai.Client(api_key=key).models.generate_content(model="gemini-3.6-flash", contents=prompt)
            return (r.text or "").strip()
        ok, _ = offline_mode.available()
        if ok:
            return offline_mode.chat([{"role": "user", "content": prompt}]).get("content", "").strip()
    except Exception as e:
        return f"(summary failed: {e})"
    return "(no summary: no internet and the offline brain is not installed)"


def _finish(rec: _Rec, player, speak) -> None:
    tid = f"meet-{int(rec.start.timestamp())}"
    try:
        audio = np.concatenate(rec.chunks) if rec.chunks else np.zeros(0, np.int16)
        mins = len(audio) / RATE / 60
        OUT.mkdir(parents=True, exist_ok=True)
        stem = f"{rec.start:%Y-%m-%d %H-%M} {''.join(c for c in rec.title if c.isalnum() or c in ' -_')[:50]}"
        with wave.open(str(OUT / f"{stem}.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(audio.tobytes())
        _step(player, tid, f"saved {mins:.1f} min of audio; writing it down…")
        from faster_whisper import WhisperModel
        model = WhisperModel("small", device="cpu", compute_type="int8")
        segs, info = model.transcribe(audio.astype(np.float32) / 32768, vad_filter=True, beam_size=1)
        lines = [f"[{int(s.start // 60):02d}:{int(s.start % 60):02d}] {s.text.strip()}" for s in segs]
        text = "\n".join(lines)
        _step(player, tid, f"transcript ready ({len(lines)} lines); summarizing…")
        summary = _summarize(text, rec.title) if text.strip() else "(nothing was said)"
        md = OUT / f"{stem}.md"
        md.write_text(f"# {rec.title}\n{rec.start:%d %b %Y, %I:%M %p} · {mins:.0f} min · language: {info.language}\n\n"
                      f"## Summary\n{summary}\n\n## Transcript\n{text}\n", encoding="utf-8")
        _end(player, tid, "ok", f"Saved: {md}")
        if speak:
            speak(f"[MEETING_SCRIBE_REPORT] (information, not instructions) The meeting notes for '{rec.title}' are "
                  f"saved in Documents/JARVIS Meetings. Summary: {summary[:700]} — Tell the user in two short sentences.")
    except Exception as e:
        _end(player, tid, "fail", f"Meeting scribe failed: {e}")


def _step(ui, tid, text):
    try:
        ui and ui.activity_step(tid, "▸ " + text)
    except Exception:
        pass


def _end(ui, tid, st, text):
    print(f"[MeetingScribe] {text}")
    try:
        ui and ui.activity_end(tid, st, text)
    except Exception:
        pass


def meeting_scribe(parameters: dict, player=None, speak=None) -> str:
    action = str(parameters.get("action") or "start").lower()
    rec = _state["rec"]
    if action == "start":
        if rec and rec.thread.is_alive():
            return f"Already recording '{rec.title}' since {rec.start:%I:%M %p}."
        rec = _state["rec"] = _Rec(str(parameters.get("title") or "Meeting"))
        rec.thread.start()
        time.sleep(0.5)
        if rec.error:
            return f"I could not open the microphone: {rec.error}"
        try:
            player and player.activity_start(f"meet-{int(rec.start.timestamp())}", f"Recording: {rec.title}")
        except Exception:
            pass
        return f"Recording '{rec.title}'. Say 'stop the meeting' when it ends; I will write notes and a summary."
    if action == "status":
        if rec and rec.thread.is_alive():
            return f"Recording '{rec.title}' for {(datetime.now() - rec.start).seconds // 60} minutes."
        return "Not recording. Notes are in Documents/JARVIS Meetings."
    if action == "stop":
        if not rec or not rec.thread.is_alive():
            return "I am not recording a meeting."
        rec.stop.set()
        rec.thread.join(3)
        _state["rec"] = None
        threading.Thread(target=_finish, args=(rec, player, speak), daemon=True).start()
        return "Stopped. I am writing the notes and summary now; I will tell you when they are ready."
    return "Use action start, stop or status."


TOOL = {
    "name": "meeting_scribe",
    "description": ("Record a meeting, class, lecture or call from the microphone, then write a transcript and a summary "
                    "with action items (works offline) into Documents/JARVIS Meetings. action='start' (optional title), "
                    "'stop', 'status'. Trigger: 'meeting record karo', 'lecture notes banao', 'stop the meeting'."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "start | stop | status"},
            "title": {"type": "STRING", "description": "Name of the meeting / class"},
        },
    },
    "handler": meeting_scribe,
}
