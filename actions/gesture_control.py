"""
Gesture control — control the laptop with your hand in front of the webcam, no touching (Nihar Sahu).
Idea from Ultron's "Project Minority"; written fresh for JARVIS with Google MediaPipe's gesture model (free, offline,
models/mediapipe/gesture_recognizer.task). Frames are never saved or sent anywhere.

  ✋ Open palm (hold)   -> play / pause music or video
  ✌️ Victory            -> next track
  👍 Thumb up          -> volume up        👎 Thumb down -> volume down
  ✊ Fist (hold)        -> mute / unmute
  ☝️ Pointing up (hold) -> wake JARVIS / stop him talking
  🤟 I-love-you (hold)  -> turn gesture control off

"Jarvis, gesture control on / off". The webcam light stays on while it runs.
"""
from __future__ import annotations

import ctypes
import threading
import time
from pathlib import Path

MODEL = Path(__file__).resolve().parent.parent / "models" / "mediapipe" / "gesture_recognizer.task"
VK = {"play": 0xB3, "next": 0xB0, "prev": 0xB1, "vol_up": 0xAF, "vol_down": 0xAE, "mute": 0xAD}
HOLD = {"Open_Palm": 0.6, "Closed_Fist": 0.8, "Pointing_Up": 0.6, "ILoveYou": 1.0, "Victory": 0.4,
        "Thumb_Up": 0.25, "Thumb_Down": 0.25}
REPEAT = {"Thumb_Up", "Thumb_Down"}          # these keep stepping while held
COOLDOWN = 1.2

on_wake = None                                # set by main.py: wakes JARVIS / interrupts speech
_st = {"thread": None, "stop": threading.Event(), "last": "", "ui": None}


def _key(name: str, times: int = 1) -> None:
    from core.platform_utils import media_key      # Windows keys, macOS osascript, Linux playerctl / pactl / wpctl
    media_key(name, times)


def _do(g: str) -> str:
    if g == "Open_Palm":
        _key("play"); return "play / pause"
    if g == "Victory":
        _key("next"); return "next track"
    if g == "Thumb_Up":
        _key("vol_up", 2); return "volume up"
    if g == "Thumb_Down":
        _key("vol_down", 2); return "volume down"
    if g == "Closed_Fist":
        _key("mute"); return "mute"
    if g == "Pointing_Up":
        if on_wake:
            on_wake()
        return "JARVIS"
    if g == "ILoveYou":
        _st["stop"].set(); return "gesture control off"
    return ""


def _loop() -> None:
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    rec = vision.GestureRecognizer.create_from_options(vision.GestureRecognizerOptions(
        base_options=BaseOptions(model_asset_path=str(MODEL)), running_mode=vision.RunningMode.VIDEO,
        min_hand_detection_confidence=0.6, min_tracking_confidence=0.5))
    import platform
    cam = cv2.VideoCapture(0, cv2.CAP_DSHOW) if platform.system() == "Windows" else cv2.VideoCapture(0)
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cur, since, last_fire, t0 = "", 0.0, 0.0, time.monotonic()
    try:
        while not _st["stop"].is_set():
            ok, frame = cam.read()
            if not ok:
                time.sleep(0.2)
                continue
            img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            res = rec.recognize_for_video(img, int((time.monotonic() - t0) * 1000))
            g = ""
            if res.gestures and res.gestures[0] and res.gestures[0][0].score > 0.65:
                g = res.gestures[0][0].category_name
                if g == "None":
                    g = ""
            now = time.monotonic()
            if g != cur:
                cur, since = g, now
            elif g and now - since >= HOLD.get(g, 0.6) and now - last_fire >= (0.5 if g in REPEAT else COOLDOWN):
                what = _do(g)
                last_fire = now
                if g not in REPEAT:
                    since = now + 99                 # one shot per hold; lower the hand to do it again
                _st["last"] = what
                ui = _st["ui"]
                if ui and what:
                    try:
                        ui.write_log(f"SYS: ✋ gesture → {what}")
                    except Exception:
                        pass
            time.sleep(0.06)
    finally:
        cam.release()
        rec.close()
        _st["thread"] = None


def gesture_control(parameters: dict, player=None) -> str:
    action = str(parameters.get("action") or "on").lower()
    t = _st["thread"]
    if action in ("on", "start", "enable"):
        if t and t.is_alive():
            return "Gesture control is already on."
        if not MODEL.exists():
            return "The gesture model is missing (models/mediapipe/gesture_recognizer.task)."
        try:
            import mediapipe  # noqa: F401
        except ImportError:
            return "Gesture control needs: pip install mediapipe"
        _st["stop"].clear()
        _st["ui"] = player
        _st["thread"] = threading.Thread(target=_loop, daemon=True, name="gestures")
        _st["thread"].start()
        return ("Gesture control on. Open palm: play or pause. Victory: next song. Thumb up or down: volume. "
                "Fist: mute. Point up: call me. I-love-you sign: turn it off.")
    if action in ("off", "stop", "disable"):
        if not (t and t.is_alive()):
            return "Gesture control is already off."
        _st["stop"].set()
        return "Gesture control off. The camera is free."
    return "Gesture control is " + ("on." if t and t.is_alive() else "off.")


TOOL = {
    "name": "gesture_control",
    "description": ("Touchless control with hand gestures in front of the webcam: open palm play/pause, victory next "
                    "track, thumb up/down volume, fist mute, point up to call JARVIS. action: on | off | status. "
                    "Trigger: 'gesture control on', 'haath se control', 'touchless mode'."),
    "parameters": {
        "type": "OBJECT",
        "properties": {"action": {"type": "STRING", "description": "on | off | status"}},
    },
    "handler": gesture_control,
}
