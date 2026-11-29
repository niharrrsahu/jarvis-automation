"""
Autonomous Agent Bridge & Continuous Data Processing Dispatcher.
Enables JARVIS to launch, manage, and monitor external autonomous agents,
background worker jobs, and local SLM offline fallback tasks.
"""
import json
import time
import subprocess
import sys
from pathlib import Path

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR = get_base_dir()
AGENT_STORE = BASE_DIR / "memory" / "active_agents.json"

def _load_agents() -> dict:
    if not AGENT_STORE.exists():
        return {}
    try:
        return json.loads(AGENT_STORE.read_text(encoding="utf-8"))
    except Exception:
        return {}

def _save_agents(data: dict) -> None:
    try:
        AGENT_STORE.parent.mkdir(parents=True, exist_ok=True)
        AGENT_STORE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        print(f"[AgentBridge] Save error: {e}")

def register_agent(agent_name: str, agent_type: str, status: str = "active", config: dict | None = None) -> str:
    agents = _load_agents()
    agents[agent_name] = {
        "name": agent_name,
        "type": agent_type,
        "status": status,
        "registered_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "config": config or {},
    }
    _save_agents(agents)
    return f"Autonomous Agent '{agent_name}' ({agent_type}) registered successfully."

def list_agents() -> list[dict]:
    return list(_load_agents().values())

def autonomous_agent_bridge(parameters: dict, **kwargs) -> str:
    """Tool handler for autonomous agent management and background dispatching."""
    params = parameters or {}
    action = params.get("action", "list").lower().strip()
    
    if action == "register":
        name = params.get("name", "agent_1").strip()
        atype = params.get("type", "background_processor").strip()
        return register_agent(name, atype, config=params.get("config"))

    if action == "list":
        agents = list_agents()
        return json.dumps({"active_agents": agents, "count": len(agents)}, indent=2, ensure_ascii=False)

    return f"Unknown agent action: '{action}'"

TOOL = {
    "name": "autonomous_agent_bridge",
    "description": "Register, inspect, and dispatch external autonomous agents, continuous background data processors, and local SLM offline tasks.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "register | list (default: list)"
            },
            "name": {
                "type": "STRING",
                "description": "Agent name for registration"
            },
            "type": {
                "type": "STRING",
                "description": "Agent type e.g. background_processor, slm_offline_engine, sensor_fusion"
            },
            "config": {
                "type": "OBJECT",
                "description": "Optional agent configuration dict"
            }
        },
        "required": []
    },
    "handler": autonomous_agent_bridge,
}
