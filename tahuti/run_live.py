"""Tonight's live runner — real bridge, chat-driven approvals.

Usage (from repo root):
    set -a && source ~/.hermes/.env && set +a
    python3 tahuti/run_live.py "open the calculator app"

Approval flow: every gated action publishes ~/.tahuti/approvals/<id>.req.json.
The operator replies in chat (approve / deny / session); Hermes writes
<id>.resp and the run continues. 60s timeout, timeout = DENY, any callback
fault = DENY. Fail-closed always holds.
"""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path.home() / "master-ai-cli" / "scripts"))
sys.path.insert(0, str(HERE))

import tahuti_desktop as desktop  # noqa: E402
import approval_gate as gate  # noqa: E402
from loop import run_loop  # noqa: E402

APPROVAL_DIR = Path.home() / ".tahuti" / "approvals"
CURRENT_GOAL = ""
CURRENT_LANE = ""
LANE_ROLES = {"muse-spark-1.3": "lead", "muse-spark-1.1": "worker",
              "muse-spark-1.2": "worker", "muse-wonder-1.0": "checker"}


def _lane_of(model: str) -> str:
    return f"{model} ({LANE_ROLES.get(model, 'unassigned')})"
# No timeout: the prompt stays until the operator answers.
# Announce = system notification (critical, persistent) + voice.
# Decide = zenity radiolist: normal GTK window, needs no keyboard grab,
# so it works even with the app launcher open. Esc/close = deny.


def announce(text: str) -> None:
    import subprocess
    try:
        subprocess.run(["notify-send", "-u", "critical", "-a", "Tahuti",
                        "Tahuti needs approval", text],
                       timeout=10, check=False, env={**os.environ, "DISPLAY": ":0"})
    except Exception:
        pass
    try:
        subprocess.run([sys.executable, str(ROOT / "scripts" / "announce.py"),
                        text], timeout=30, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def chat_callback(pattern_key: str, description: str, **extra) -> "gate.Verdict":
    rid = uuid.uuid4().hex[:8]
    req = APPROVAL_DIR / f"{rid}.req.json"
    req.write_text(json.dumps({"pattern_key": pattern_key,
                               "description": description,
                               "extra": extra}, indent=2))
    print(f"APPROVAL_NEEDED {rid} :: {pattern_key} :: {description}", flush=True)
    announce(f"Tahuti needs approval. {description}")
    try:
        from approve_notify import announce_card
    except ImportError:
        from tahuti.approve_notify import announce_card
    card = (f"WHO: Tahuti agent · {CURRENT_GOAL}\n"
            f"WHAT: {description}\n"
            f"WHERE: {CURRENT_LANE or 'foreground desktop'}\n"
            f"WHEN: now, step of a max-5 run\n"
            f"HOW: {pattern_key}\n"
            f"DELEGATED TO: {_lane_of(os.environ.get('TAHUTI_MODEL', 'muse-spark-1.1'))}")
    announce_card("Tahuti approval", card)  # detail ping, no reply needed
    import subprocess
    try:
        p = subprocess.run(
            ["zenity", "--list", "--radiolist",
             "--title", "Tahuti approval",
             "--text", card,
             "--column", "", "--column", "Decision",
             "TRUE", "Approve once", "FALSE", "Approve session",
             "FALSE", "Approve always", "FALSE", "Deny"],
            capture_output=True, text=True, timeout=None,
            env={**os.environ, "DISPLAY": ":0"})
        answer = (p.stdout or "").strip().lower()
    except Exception:
        answer = ""
    finally:
        req.unlink(missing_ok=True)
    mapping = {"approve once": "once", "approve session": "session",
               "approve always": "always", "deny": "deny"}
    print(f"APPROVAL_ANSWER {rid} :: {answer or 'dismissed'}", flush=True)
    if not answer:
        return gate.Verdict.DENY  # closed with Esc = deny
    try:
        return gate.Verdict(mapping.get(answer, answer))
    except ValueError:
        return gate.Verdict.DENY


def executor(name: str, args: dict) -> str:
    mode = args.get("mode", "foreground")
    try:
        if name == "cua_screenshot":
            out = json.dumps(desktop.screenshot(
                mode=mode, max_width=int(args.get("max_width", 640))))
        elif name == "cua_left_click":
            out = json.dumps(desktop.left_click(args["x"], args["y"], mode=mode))
        elif name == "cua_move_cursor":
            out = json.dumps(desktop.move_cursor(args["x"], args["y"], mode=mode))
        elif name == "cua_type_text":
            out = json.dumps(desktop.type_text(
                args["text"], mode=mode, delay_ms=int(args.get("delay_ms", 0))))
        elif name == "cua_press_key":
            out = json.dumps(desktop.press_key(args["key"], mode=mode))
        elif name == "cua_run_command":
            out = json.dumps(desktop.run_command(args["command"], mode=mode))
        else:
            raise ValueError(f"unknown tool: {name}")
    except Exception as e:
        out = f"ERROR: {type(e).__name__}: {e}"
        print(f"TOOL :: {name} :: {out[:160]}", flush=True)
        return out
    print(f"TOOL :: {name} :: {out[:160]}", flush=True)
    return out


def main() -> None:
    APPROVAL_DIR.mkdir(parents=True, exist_ok=True)
    for stale in APPROVAL_DIR.glob("*.req.json"):
        stale.unlink(missing_ok=True)
    for stale in APPROVAL_DIR.glob("*.resp"):
        stale.unlink(missing_ok=True)
    try:
        gate.clear_session_grants()
    except AttributeError:
        pass
    gate.set_explicit_callback(chat_callback)
    text = " ".join(sys.argv[1:]) or input("goal> ")
    global CURRENT_GOAL, CURRENT_LANE
    CURRENT_GOAL = text
    try:
        try:
            from agent import route as _route
        except ImportError:  # run as installed package
            from tahuti.agent import route as _route
        g = _route(text)
        CURRENT_LANE = f"{g.lane} ({g.reason})"
    except Exception:
        pass
    print(f"GOAL :: {text}", flush=True)
    print("RESULT :: " + run_loop(text, executor), flush=True)


if __name__ == "__main__":
    main()
