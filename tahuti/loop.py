"""Tahuti agent loop — goal in, lane-routed tool turns out.

Look → act → look against Muse Spark with the cua_* desktop tools.
Hard cap MAX_STEPS turns. Every real action passes the shared approval
gate (fails closed: no human present means DENY).

Model policy lives in docs/models.md: spark-1.3 lead, 1.1/1.2 workers,
wonder checker, reasoning_effort medium, max_tokens floor 500.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

API = "https://api.meta.ai/v1/chat/completions"
# Routing law lives in tahuti/routing.py; fallback preserves old behavior.
try:
    from tahuti.routing import MAX_TOKENS as _ROUTING_MAX_TOKENS
    from tahuti.routing import MODELS as _ROUTING_MODELS  # type: ignore
    from tahuti.routing import REASONING_EFFORT as _EFFORTS
    from tahuti.routing import TOKEN_FLOORS as _FLOORS
    from tahuti.routing import resolve_lane as _resolve_lane
    _HAS_ROUTING = True
except ImportError:
    try:
        from routing import MAX_TOKENS as _ROUTING_MAX_TOKENS
        from routing import MODELS as _ROUTING_MODELS  # type: ignore
        from routing import REASONING_EFFORT as _EFFORTS
        from routing import TOKEN_FLOORS as _FLOORS
        from routing import resolve_lane as _resolve_lane
        _HAS_ROUTING = True
    except ImportError:
        _ROUTING_MODELS = ["muse-spark-1.1", "muse-spark-1.2"]
        _ROUTING_MAX_TOKENS = 500
        _FLOORS = {}
        _EFFORTS = {}
        _resolve_lane = None  # type: ignore
        _HAS_ROUTING = False

# ── SSOT: ~/.master_ai_active_model governs everything except capability-locks ──
def _read_active_model_file() -> str:
    try:
        from tahuti.active_model import get_pinned_for_tahuti  # type: ignore
        return get_pinned_for_tahuti()
    except Exception:
        try:
            from active_model import get_pinned_for_tahuti  # type: ignore
            return get_pinned_for_tahuti()
        except Exception:
            pass
    # Fallback inline read (no import)
    try:
        p = os.path.join(os.path.expanduser("~"), ".master_ai_active_model")
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8", errors="ignore") as f:
                raw = f.read().strip()
            # Only Muse IDs are runnable by Tahuti
            if raw.startswith("muse-"):
                return raw
    except Exception:
        pass
    return ""

MODEL_OVERRIDE = os.environ.get("TAHUTI_MODEL") or _read_active_model_file() or None
MODELS = [
    m.strip()
    for m in os.environ.get("TAHUTI_MODELS", ",".join(_ROUTING_MODELS)).split(",")
    if m.strip()
] or _ROUTING_MODELS
# If pin exists and TAHUTI_MODELS not explicitly set, pin wins per owner law
if MODEL_OVERRIDE and not os.environ.get("TAHUTI_MODELS"):
    MODELS = [MODEL_OVERRIDE]
MAX_STEPS = 5
MAX_TOKENS = _ROUTING_MAX_TOKENS
USAGE_LOG = os.environ.get("TAHUTI_USAGE_LOG", "usage.log")

def _load_capabilities() -> str:
    """Return a one-line summary of this agent's tools, lanes, and policy."""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(here, "capabilities.json")
        with open(path, "r", encoding="utf-8") as f:
            cap = json.load(f)
        tool_names = [t["name"] for t in cap.get("tools", [])]
        file_tool_names = [t["name"] for t in cap.get("file_tools", [])]
        lane_lines = []
        for lane in cap.get("lanes", []):
            models = ", ".join(lane.get("models", [])) or "unassigned"
            lane_lines.append(f"{lane['name']} ({models})")
        policy = cap.get("delegation", {}).get("policy", "")
        return (
            f"CAPABILITIES: tools=[{', '.join(tool_names + file_tool_names)}]; "
            f"lanes=[{'; '.join(lane_lines)}]; policy={policy}"
        )
    except Exception:
        return ""


def _load_framework_fragment() -> str:
    try:
        try:
            from tahuti.framework import system_prompt_fragment as _fw_frag
        except ImportError:
            from framework import system_prompt_fragment as _fw_frag
        return _fw_frag()
    except Exception:
        return ""


SYSTEM = (
    "You operate a Linux desktop ONLY through the cua_* tools. "
    "Never describe the host shell; the tools are the whole machine. "
    "Emit tool calls with minimal commentary. "
    "When the goal is visibly complete, reply DONE with one short line. "
    + _load_capabilities()
    + _load_framework_fragment()
)


def _post(payload: dict, model: str) -> dict:
    key = os.environ.get("MODEL_API_KEY", "")
    req = urllib.request.Request(
        API,
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        body = json.load(r)
    try:  # spend audit: one line per call for the $150 watch
        u = body.get("usage", {})
        with open(USAGE_LOG, "a") as f:
            f.write(json.dumps({"model": body.get("model", model),
                                "prompt": u.get("prompt_tokens"),
                                "completion": u.get("completion_tokens"),
                                "total": u.get("total_tokens")}) + "\n")
    except Exception:
        pass
    return body


def _trim_screenshots(messages: list) -> list:
    """Keep only the latest screenshot; older ones become placeholders.

    Base64 vision payloads accumulate every turn and burned 509k tokens
    in one 11-call run. History keeps decisions, drops old pixels.
    """
    id_to_name = {}
    for msg in messages:
        for tc in msg.get("tool_calls") or []:
            if tc.get("id"):
                id_to_name[tc["id"]] = (tc.get("function") or {}).get("name")
    shots = [i for i, m in enumerate(messages)
             if id_to_name.get(m.get("tool_call_id")) == "cua_screenshot"]
    for i in shots[:-1]:
        messages[i]["content"] = "[earlier screenshot dropped]"
    return messages


def run_loop(goal: str, executor) -> str:
    """Run at most MAX_STEPS tool turns. executor(name, args) -> str."""
    try:  # router verdict binds tool choice: visible goals act visibly
        try:
            from agent import route as _route
        except ImportError:
            from tahuti.agent import route as _route
        _g = _route(goal)
        lane_rule = (f" ROUTER VERDICT (binding): lane={_g.lane} ({_g.reason})."
                     " Foreground/show-me goals must use visible tools only"
                     " (screenshot, click, type, key, launch visible apps) —"
                     " never background shell commands for visible results."
                     " Background lane: shell commands only, no screenshots.")
    except Exception:
        lane_rule = ""
    messages: list = [{"role": "system", "content": SYSTEM + lane_rule},
                      {"role": "user", "content": goal}]
    tools = [
        {"type": "function", "function": {
            "name": "cua_screenshot",
            "description": "Capture the screen as a PNG, returned base64-encoded.",
            "parameters": {"type": "object", "properties": {
                "mode": {"type": "string", "enum": ["foreground", "background"], "description": "approval mode"},
                "max_width": {"type": "integer", "description": "max width in pixels"},
            }, "required": []},
        }},
        {"type": "function", "function": {
            "name": "cua_left_click",
            "description": "Left-click at (x, y) on the desktop.",
            "parameters": {"type": "object", "properties": {
                "x": {"type": "integer", "description": "x coordinate"},
                "y": {"type": "integer", "description": "y coordinate"},
                "mode": {"type": "string", "enum": ["foreground", "background"], "description": "approval mode"},
            }, "required": ["x", "y"]},
        }},
        {"type": "function", "function": {
            "name": "cua_right_click",
            "description": "Right-click at (x, y) on the desktop.",
            "parameters": {"type": "object", "properties": {
                "x": {"type": "integer", "description": "x coordinate"},
                "y": {"type": "integer", "description": "y coordinate"},
                "mode": {"type": "string", "enum": ["foreground", "background"], "description": "approval mode"},
            }, "required": ["x", "y"]},
        }},
        {"type": "function", "function": {
            "name": "cua_move_cursor",
            "description": "Move the pointer to (x, y) without clicking.",
            "parameters": {"type": "object", "properties": {
                "x": {"type": "integer", "description": "x coordinate"},
                "y": {"type": "integer", "description": "y coordinate"},
                "mode": {"type": "string", "enum": ["foreground", "background"], "description": "approval mode"},
            }, "required": ["x", "y"]},
        }},
        {"type": "function", "function": {
            "name": "cua_type_text",
            "description": "Type text into the focused window.",
            "parameters": {"type": "object", "properties": {
                "text": {"type": "string", "description": "text to type"},
                "delay_ms": {"type": "integer", "description": "delay between keystrokes in ms"},
                "mode": {"type": "string", "enum": ["foreground", "background"], "description": "approval mode"},
            }, "required": ["text"]},
        }},
        {"type": "function", "function": {
            "name": "cua_press_key",
            "description": "Press a named key (Return, Escape, Tab, ctrl+s, ...).",
            "parameters": {"type": "object", "properties": {
                "key": {"type": "string", "description": "key name"},
                "mode": {"type": "string", "enum": ["foreground", "background"], "description": "approval mode"},
            }, "required": ["key"]},
        }},
        {"type": "function", "function": {
            "name": "cua_run_command",
            "description": "Run a shell command on this machine.",
            "parameters": {"type": "object", "properties": {
                "command": {"type": "string", "description": "shell command"},
                "mode": {"type": "string", "enum": ["foreground", "background"], "description": "approval mode"},
            }, "required": ["command"]},
        }},
    ]
    refused = 0
    for turn in range(MAX_STEPS):
        model = MODEL_OVERRIDE if MODEL_OVERRIDE else MODELS[turn % len(MODELS)]
        effort = _EFFORTS.get(model, "medium") if _HAS_ROUTING else "medium"
        tokens = _FLOORS.get(model, MAX_TOKENS) if _HAS_ROUTING else MAX_TOKENS
        if model == "muse-wonder-1.0":
            tokens = max(tokens, 200)
        else:
            tokens = max(tokens, 500)
        try:
            d = _post({"model": model, "messages": messages, "tools": tools,
                       "reasoning_effort": effort, "max_tokens": tokens}, model)
        except urllib.error.URLError as e:
            return f"(halted: API/connection failure — {e})"
        except json.JSONDecodeError:
            return "(halted: API returned invalid JSON)"
        msg = d["choices"][0]["message"]
        calls = msg.get("tool_calls") or []
        if not calls:
            return msg.get("content") or "(no reply)"
        messages.append({"role": "assistant", "content": msg.get("content"),
                         "tool_calls": calls})
        for c in calls:
            fn = c["function"]
            try:
                out = executor(fn["name"], json.loads(fn.get("arguments") or "{}"))
            except Exception as e:  # executor faults never kill the loop
                out = f"ERROR: {e}"
            text = str(out)
            # Screenshots are base64 vision payloads — never truncate those.
            if fn["name"] != "cua_screenshot":
                text = text[:4000]
            messages.append({"role": "tool", "tool_call_id": c["id"],
                             "content": text})
            # Parse tool result; any ok-is-not-True or error field is a failure.
            # Screenshots carry no "ok" key — their "data" payload IS success.
            failed = True
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict) and "error" not in parsed:
                    if parsed.get("ok") is True or parsed.get("data"):
                        failed = False
            except (json.JSONDecodeError, TypeError):
                pass
            if fn["name"] == "cua_screenshot":
                refused = 0 if not failed else refused + 1
            elif failed:
                refused += 1
            if refused >= 2:
                return "(halted: consecutive actions refused — not acting blind)"
        messages = _trim_screenshots(messages)
    return "(step cap reached — goal unfinished)"


def main() -> None:
    import sys
    try:
        from tahuti.agent import route
    except ImportError:  # run as a file inside tahuti/
        from agent import route
    text = " ".join(sys.argv[1:]) or input("goal> ")
    goal = route(text)
    print(f"lane: {goal.lane} ({goal.reason})")

    def stub(name, args):
        return f"STUBBED {name} {args} (no desktop touched)"
    print(run_loop(text, stub))


if __name__ == "__main__":
    main()
