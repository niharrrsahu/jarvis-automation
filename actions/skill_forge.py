"""
Skill Forge — JARVIS writes itself a new skill when you ask for one (Nihar Sahu).
Idea from Ultron's "Project Prometheus"; written fresh for JARVIS, with a human in the loop.

  "Jarvis, ek naya skill banao jo Bitcoin ka price INR mein bataye"
     1. the AI writes a plugin (plugins/<name>.py, the same format as plugins/_template.py)
     2. JARVIS checks it: it must compile, define PLUGIN + run(), and must not use eval/exec, shell commands,
        file deletion, the registry or raw Windows calls
     3. the HUD shows CONFIRM with what the skill does and what it imports — nothing is installed without you
     4. on CONFIRM it is saved, loaded and usable at once (JARVIS reconnects for a second to learn it)

"list" shows forged skills, "remove" deletes one (with CONFIRM).
"""
from __future__ import annotations

import ast
import json
import re
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
PLUGINS = BASE / "plugins"
on_install = None          # set by main.py: reloads plugins and refreshes the live session

BANNED_CALLS = {"eval", "exec", "compile", "__import__", "rmtree", "unlink", "rmdir", "removedirs", "startfile"}
BANNED_OS = {"system", "popen", "remove", "kill", "spawnl", "spawnv", "execv", "execl", "chmod", "rename", "replace"}
BANNED_IMPORTS = {"ctypes", "winreg", "_winreg", "pickle", "marshal", "shutil", "multiprocessing", "socketserver"}
SHELL_TRUE = re.compile(r"shell\s*=\s*True")

_GUIDE = """Write ONE complete Python file that is a JARVIS plugin. Exact shape:

PLUGIN = {
    "name": "<snake_case_name>",
    "description": "<when to use it, trigger phrases, 1-2 sentences>",
    "parameters": {"type": "OBJECT", "properties": {"<arg>": {"type": "STRING", "description": "..."}}, "required": []},
}

def run(parameters: dict, player=None, session_memory=None) -> str:
    ...  # do the job, return one short spoken sentence; catch every error and return a sentence instead of raising

Rules: standard library + requests + psutil only. Use free public APIs that need no key. No eval/exec, no
subprocess/os.system, no deleting files, no registry, no ctypes. Timeouts on every network call (10 s).
Parameter types are uppercase: STRING, INTEGER, NUMBER, BOOLEAN, OBJECT, ARRAY. Reply with the code only."""


def _gen(request: str) -> str:
    prompt = f"{_GUIDE}\n\nThe skill to build: {request}"
    from core import offline_mode
    if offline_mode.internet_ok():
        from google import genai
        key = json.loads((BASE / "config" / "api_keys.json").read_text(encoding="utf-8"))["gemini_api_key"]
        txt = genai.Client(api_key=key).models.generate_content(model="gemini-3.6-flash", contents=prompt).text or ""
    else:
        txt = offline_mode.chat([{"role": "user", "content": prompt}]).get("content", "")
    m = re.search(r"```(?:python)?\s*(.*?)```", txt, re.S)
    return (m.group(1) if m else txt).strip() + "\n"


def check(code: str) -> tuple[str, list[str], str]:
    """Returns (name, imports, problem). problem == '' means the code passed."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return "", [], f"does not compile: {e}"
    name, imports, has_run = "", set(), False
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            imports |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            imports.add((n.module or "").split(".")[0])
        elif isinstance(n, ast.Call):
            f = n.func
            fn = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
            mod = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else ""
            if fn in BANNED_CALLS or (mod == "os" and fn in BANNED_OS):
                return "", sorted(imports), f"uses a blocked call: {fn}()"
        elif isinstance(n, ast.FunctionDef) and n.name == "run":
            has_run = True
        elif isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PLUGIN" for t in n.targets):
            try:
                name = ast.literal_eval(n.value).get("name", "")
            except Exception:
                return "", sorted(imports), "PLUGIN is not a plain dict"
    bad = imports & (BANNED_IMPORTS | {"subprocess"})
    if bad:
        return name, sorted(imports), f"imports blocked modules: {', '.join(sorted(bad))}"
    if SHELL_TRUE.search(code):
        return name, sorted(imports), "runs shell commands"
    if not has_run or not re.fullmatch(r"[a-z_][a-z0-9_]{2,40}", name or ""):
        return name, sorted(imports), "missing run() or a valid PLUGIN name"
    return name, sorted(imports), ""


def _install(name: str, code: str, request: str) -> str:
    path = PLUGINS / f"{name}.py"
    head = f'"""Forged by JARVIS Skill Forge on {datetime.now():%Y-%m-%d %H:%M} for: {request[:150]}"""\n# forged-skill\n'
    path.write_text(head + code, encoding="utf-8")
    if on_install:
        try:
            on_install(name)
        except Exception as e:
            return f"Saved {path.name}, but reloading failed ({e}); restart JARVIS to use it."
    return f"New skill '{name}' is installed and ready. Ask me to use it."


def _forged() -> list[Path]:
    return [p for p in PLUGINS.glob("*.py") if not p.name.startswith("_")
            and "# forged-skill" in p.read_text(encoding="utf-8", errors="ignore")[:400]]


def skill_forge(parameters: dict, player=None) -> str:
    action = str(parameters.get("action") or "create").lower()
    from core import confirm
    if action == "list":
        f = _forged()
        return ("Skills I built: " + ", ".join(p.stem for p in f)) if f else "I have not built any skills yet."
    if action == "remove":
        n = str(parameters.get("name") or "").strip()
        p = next((x for x in _forged() if x.stem == n), None)
        if not p:
            return f"No forged skill named '{n}'."
        def rm() -> str:
            p.unlink()
            if on_install:
                on_install(n)
            return f"Removed the skill {n}."
        return confirm.request(key="skill_remove", title=f"Remove skill '{n}'?", detail=str(p), run=rm)
    request = str(parameters.get("request") or "").strip()
    if not request:
        return "Tell me what the new skill should do."
    last = ""
    for _ in range(2):
        try:
            code = _gen(request + (f"\n(Your last attempt was rejected because it {last}. Fix that.)" if last else ""))
        except Exception as e:
            return f"I could not write the skill: {e}"
        name, imports, problem = check(code)
        if not problem:
            break
        last = problem
    else:
        return f"I wrote the skill twice but it failed my safety check: {last}. Nothing was installed."
    if (PLUGINS / f"{name}.py").exists():
        name = f"{name}_2"
        code = re.sub(r'("name"\s*:\s*")[^"]+(")', rf"\g<1>{name}\g<2>", code, count=1)
    desc = ""
    m = re.search(r'"description"\s*:\s*\(?\s*"([^"]{0,200})', code)
    if m:
        desc = m.group(1)
    lines = code.count("\n")
    return confirm.request(
        key="skill_forge", title=f"Install new skill '{name}'?",
        detail=f"{desc} — {lines} lines, uses: {', '.join(imports) or 'nothing extra'}. Safety check passed.",
        run=lambda: _install(name, code, request))


TOOL = {
    "name": "skill_forge",
    "description": ("Build JARVIS a NEW skill/tool on request when no existing tool can do it (e.g. 'make a skill that "
                    "tells the Bitcoin price in rupees', 'naya tool banao jo ...'). It writes the code, safety-checks it "
                    "and installs it after the user presses CONFIRM on the HUD. action='create' with request, 'list', "
                    "'remove' with name."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "create (default) | list | remove"},
            "request": {"type": "STRING", "description": "What the new skill must do, with every detail"},
            "name": {"type": "STRING", "description": "With remove: the skill name"},
        },
    },
    "handler": skill_forge,
}
