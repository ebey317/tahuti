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
import sys
import threading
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
TIMEOUT = 60


def chat_callback(pattern_key: str, description: str, **extra) -> "gate.Verdict":
    rid = uuid.uuid4().hex
    req, resp = APPROVAL_DIR / f"{rid}.req.json", APPROVAL_DIR / f"{rid}.resp"
    req.write_text(json.dumps({"pattern_key": pattern_key,
                               "description": description,
                               "extra": extra}, indent=2))
    print(f"APPROVAL_NEEDED {rid} :: {pattern_key} :: {description}", flush=True)
    deadline = time.time() + TIMEOUT
    verdict = None
    while time.time() < deadline:
        if resp.exists():
            verdict = resp.read_text().strip().lower()
            break
        time.sleep(0.25)
    req.unlink(missing_ok=True)
    resp.unlink(missing_ok=True)
    if verdict is None:
        print(f"APPROVAL_TIMEOUT {rid} -> DENY", flush=True)
        return gate.Verdict.DENY
    mapping = {"approve": "once", "yes": "once", "once": "once",
               "deny": "deny", "no": "deny",
               "session": "session", "always": "always"}
    try:
        return gate.Verdict(mapping.get(verdict, verdict))
    except ValueError:
        return gate.Verdict.DENY


def executor(name: str, args: dict) -> str:
    mode = args.get("mode", "foreground")
    if name == "cua_screenshot":
        return json.dumps(desktop.screenshot(
            mode=mode, max_width=int(args.get("max_width", 960))))
    if name == "cua_left_click":
        return json.dumps(desktop.left_click(args["x"], args["y"], mode=mode))
    if name == "cua_move_cursor":
        return json.dumps(desktop.move_cursor(args["x"], args["y"], mode=mode))
    if name == "cua_type_text":
        return json.dumps(desktop.type_text(
            args["text"], mode=mode, delay_ms=int(args.get("delay_ms", 0))))
    if name == "cua_press_key":
        return json.dumps(desktop.press_key(args["key"], mode=mode))
    if name == "cua_run_command":
        return json.dumps(desktop.run_command(args["command"], mode=mode))
    raise ValueError(f"unknown tool: {name}")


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
    print(f"GOAL :: {text}", flush=True)
    print("RESULT :: " + run_loop(text, executor), flush=True)


if __name__ == "__main__":
    main()
