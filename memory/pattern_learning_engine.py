"""
Pattern Learning Engine & Workflow Predictor for Driverless PC Automation.
Continuously analyzes Nihar's interaction traces, keyboard/window sequences,
app habits, and project workflows to build predictive model entries in memory/pattern_learning.json.
"""
import json
import time
from datetime import datetime
from pathlib import Path
from threading import Lock
import sys

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR = get_base_dir()
PATTERN_FILE = BASE_DIR / "memory" / "pattern_learning.json"
_lock = Lock()

def _load_patterns() -> dict:
    if not PATTERN_FILE.exists():
        return {"sequences": [], "app_usage": {}, "shortcut_habits": {}, "preferences": {}}
    with _lock:
        try:
            return json.loads(PATTERN_FILE.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[PatternLearningEngine] ⚠️ Load error: {e}")
            return {"sequences": [], "app_usage": {}, "shortcut_habits": {}, "preferences": {}}

def _save_patterns(data: dict) -> None:
    with _lock:
        try:
            PATTERN_FILE.parent.mkdir(parents=True, exist_ok=True)
            PATTERN_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            print(f"[PatternLearningEngine] ⚠️ Save error: {e}")

def record_workflow_event(action_name: str, app_title: str, details: dict | None = None) -> None:
    """Record a user or AI workflow interaction event for continuous machine learning."""
    data = _load_patterns()
    
    # 1. Update app usage frequency
    app_key = (app_title or "Unknown").strip()[:60]
    if app_key:
        app_stats = data.get("app_usage", {})
        app_stats[app_key] = app_stats.get(app_key, 0) + 1
        data["app_usage"] = app_stats

    # 2. Record action sequence trace
    seq = data.get("sequences", [])
    entry = {
        "timestamp": datetime.now().isoformat(),
        "action": action_name,
        "app": app_key,
        "details": details or {},
    }
    seq.append(entry)
    data["sequences"] = seq[-200:]  # keep last 200 interaction traces

    # 3. Track shortcut habits
    if action_name in ("hotkey", "new_tab", "close_tab", "next_tab", "prev_tab", "type_address_bar"):
        habits = data.get("shortcut_habits", {})
        habits[action_name] = habits.get(action_name, 0) + 1
        data["shortcut_habits"] = habits

    _save_patterns(data)
    print(f"[PatternLearningEngine] 🧠 Learned workflow event: {action_name} in [{app_key}]")

def predict_next_action(current_app: str, current_action: str) -> dict:
    """
    Predict likely next action based on historical sequence frequency.
    Used by JARVIS to pre-fetch context or offer zero-latency execution.
    """
    data = _load_patterns()
    seq = data.get("sequences", [])
    
    candidates = {}
    for i in range(len(seq) - 1):
        curr = seq[i]
        nxt = seq[i + 1]
        if curr.get("action") == current_action or curr.get("app") == current_app:
            next_act = nxt.get("action", "unknown")
            candidates[next_act] = candidates.get(next_act, 0) + 1

    if not candidates:
        return {"predicted_action": "none", "confidence": 0.0}

    best_action = max(candidates, key=candidates.get)
    total_matches = sum(candidates.values())
    confidence = round(candidates[best_action] / total_matches, 2)

    return {
        "predicted_action": best_action,
        "confidence": confidence,
        "total_observations": total_matches,
    }

def get_learning_summary() -> str:
    """Return human-readable summary of learned workflow patterns."""
    data = _load_patterns()
    top_apps = sorted(data.get("app_usage", {}).items(), key=lambda x: x[1], reverse=True)[:5]
    top_shortcuts = sorted(data.get("shortcut_habits", {}).items(), key=lambda x: x[1], reverse=True)[:5]
    
    summary = {
        "total_recorded_sequences": len(data.get("sequences", [])),
        "frequent_applications": top_apps,
        "frequent_shortcuts": top_shortcuts,
    }
    return json.dumps(summary, indent=2, ensure_ascii=False)

def pattern_learning_engine(parameters: dict, **kwargs) -> str:
    """Tool handler for pattern learning queries and predictions."""
    params = parameters or {}
    action = params.get("action", "summary").lower().strip()
    
    if action == "predict":
        app = params.get("app", "")
        act = params.get("current_action", "")
        return json.dumps(predict_next_action(app, act), indent=2, ensure_ascii=False)
        
    return get_learning_summary()

TOOL = {
    "name": "pattern_learning_engine",
    "description": "Access autonomous self-learning pattern engine: retrieve learned workflow summaries, frequent shortcuts, or predict next user actions based on interaction history.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "summary | predict (default: summary)"
            },
            "app": {
                "type": "STRING",
                "description": "Current app title for prediction"
            },
            "current_action": {
                "type": "STRING",
                "description": "Current action for prediction"
            }
        },
        "required": []
    },
    "handler": pattern_learning_engine,
}
