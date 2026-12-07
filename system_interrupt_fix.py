"""
System Interrupt Fix & Global Esc Key Binding Engine for JARVIS.
Binds Escape key at OS and UI levels to halt speech, cancel running tasks,
clear action queues, and return JARVIS to idle state instantly upon keypress.
"""
import ctypes
import os
import platform
import sys
import threading
import time

_OS = platform.system()
_CALLBACKS = []
_RUNNING = False
_LOCK = threading.Lock()
INTERRUPT_TRIGGERED = False

def register_interrupt_callback(callback_func):
    """Register a function to be called instantly when Esc key interrupt fires."""
    with _LOCK:
        if callback_func not in _CALLBACKS:
            _CALLBACKS.append(callback_func)
    print(f"[SystemInterruptFix] Registered interrupt callback: {getattr(callback_func, '__name__', str(callback_func))}")

def trigger_global_interrupt(reason: str = "Esc Keypress"):
    """Instantly halt all running tasks, speech output, and clear queues."""
    global INTERRUPT_TRIGGERED
    INTERRUPT_TRIGGERED = True
    print(f"\n[SystemInterruptFix] [INTERRUPT] INSTANT SYSTEM INTERRUPT TRIGGERED ({reason})")

    # Call registered callbacks
    with _LOCK:
        for cb in list(_CALLBACKS):
            try:
                cb()
            except Exception as e:
                print(f"[SystemInterruptFix] Callback error: {e}")

    # Reset trigger flag after short pause
    def _reset():
        time.sleep(0.3)
        global INTERRUPT_TRIGGERED
        INTERRUPT_TRIGGERED = False

    threading.Thread(target=_reset, daemon=True).start()

def _esc_key_monitor_loop():
    """Background daemon thread listening for global Esc keypress (VK_ESCAPE = 0x1B)."""
    global _RUNNING
    _RUNNING = True
    was_pressed = False

    print("[SystemInterruptFix] Global Esc Key listener active...")
    while _RUNNING:
        try:
            if _OS == "Windows":
                key_state = ctypes.windll.user32.GetAsyncKeyState(0x1B)
                is_pressed = bool(key_state & 0x8000)          # held now (bit 0 is unreliable: any app's old press)
                
                if is_pressed and not was_pressed:
                    trigger_global_interrupt("Global Windows Esc Keypress")
                was_pressed = is_pressed
            time.sleep(0.02)  # 20ms polling interval (50 Hz response rate)
        except Exception as e:
            time.sleep(0.1)

def start_global_esc_listener(callback=None):
    """Start global Esc key listener daemon thread."""
    if callback:
        register_interrupt_callback(callback)

    global _RUNNING
    if not _RUNNING:
        if _OS != "Windows":
            # macOS / Linux: a global keyboard hook through pynput (macOS asks for Accessibility permission once)
            try:
                from core.platform_utils import esc_listener
                _RUNNING = esc_listener(lambda: trigger_global_interrupt(f"Global {_OS} Esc Keypress"))
            except Exception as e:
                print(f"[SystemInterruptFix] Esc listener unavailable on {_OS}: {e}")
            return
        t = threading.Thread(target=_esc_key_monitor_loop, daemon=True)
        t.start()
        print("[SystemInterruptFix] Global Esc Key listener thread started.")

def stop_global_esc_listener():
    global _RUNNING
    _RUNNING = False

if __name__ == "__main__":
    print("=" * 60)
    print(" [FIX] JARVIS SYSTEM INTERRUPT FIX & ESC BINDING VERIFICATION")
    print("=" * 60)
    print("Starting Esc Key Listener test...")

    def test_handler():
        print("  [TEST CALLBACK] Esc key interrupt received! Tasks halted.")

    start_global_esc_listener(callback=test_handler)
    print("\nPress 'Esc' key on your keyboard to test instant interrupt (Press Ctrl+C to exit test)...")

    try:
        for i in range(1, 4):
            time.sleep(1)
            print(f"Monitoring... ({i}/3s)")
    except KeyboardInterrupt:
        print("\nTest exited.")

    stop_global_esc_listener()
    print("System interrupt fix verification complete!")
