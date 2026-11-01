"""Tonight's live runner — real bridge, chat-driven approvals.

Usage (from repo root):
    set -a && source ~/.hermes/.env && set +a
    python3 tahuti/run_live.py "open the calculator app"

Approval flow: every gated action publishes a .req.json under
~/.tahuti/approvals/<run-id>/. The operator replies in chat
(approve / deny / session); Hermes writes <id>.resp and the run
continues. 60s timeout, timeout = DENY, any callback fault = DENY.
Fail-closed always holds.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path.home() / "master-ai-cli" / "scripts"))
sys.path.insert(0, str(HERE))

import approval_gate as gate  # noqa: E402
import reply_router  # noqa: E402
import tahuti_desktop as desktop  # noqa: E402
from loop import run_loop  # noqa: E402

APPROVAL_DIR = Path.home() / ".tahuti" / "approvals"
RUN_DIR: Path | None = None
CURRENT_GOAL = ""
CURRENT_LANE = ""
LANE_ROLES = {"muse-spark-1.3": "lead", "muse-spark-1.1": "worker",
              "muse-spark-1.2": "worker", "muse-wonder-1.0": "checker"}

def _active_model_readout() -> str:
    try:
        from tahuti.active_model import get_visible_readout
        return get_visible_readout()["status_line"]
    except Exception:
        try:
            p = Path.home() / ".master_ai_active_model"
            raw = p.read_text().strip() if p.exists() else ""
            return f"model={raw}" if raw else "model=auto"
        except Exception:
            return "model=auto"



# System python3 (3.10 on this host) has python3-gi; the runtime python3 may not.
SYS_PYTHON3 = "/usr/bin/python3"
DIALOG_SCRIPT = HERE / "approve_dialog.py"
APPROVAL_TIMEOUT = 120

AVATAR_SCRIPT = Path.home() / "master-ai-cli" / "ninja" / "avatar_approval.py"

_VALID_VERDICTS = {"once", "session", "always", "deny"}


def _ask_approval_subprocess(card: str) -> str:
    """Spawn the GTK dialog under the system python3; fail-closed."""
    with tempfile.NamedTemporaryFile("w", suffix=".card", delete=False) as tmp:
        tmp.write(card)
        card_path = tmp.name
    try:
        proc = subprocess.run(
            [SYS_PYTHON3, str(DIALOG_SCRIPT), "--ask", card_path],
            capture_output=True,
            text=True,
            timeout=APPROVAL_TIMEOUT,
            env={**os.environ, "DISPLAY": ":0"},
        )
        answer = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "deny"
        return answer if answer in ("once", "session", "always", "deny") else "deny"
    except Exception as exc:
        print(f"APPROVAL_DIALOG_ERROR :: {type(exc).__name__}: {exc}", flush=True)
        return "deny"
    finally:
        Path(card_path).unlink(missing_ok=True)


def _ask_avatar_subprocess(card: str) -> str:
    """Spawn the Ninja avatar approval surface under /usr/bin/python3; fail-closed."""
    with tempfile.NamedTemporaryFile("w", suffix=".card", delete=False) as tmp:
        tmp.write(card)
        card_path = tmp.name
    try:
        proc = subprocess.run(
            [SYS_PYTHON3, str(AVATAR_SCRIPT), "--ask", card_path],
            capture_output=True,
            text=True,
            timeout=APPROVAL_TIMEOUT,
            env={**os.environ, "DISPLAY": ":0"},
        )
        answer = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "deny"
        return answer if answer in _VALID_VERDICTS else "deny"
    except Exception as exc:
        print(f"AVATAR_APPROVAL_ERROR :: {type(exc).__name__}: {exc}", flush=True)
        return "deny"
    finally:
        Path(card_path).unlink(missing_ok=True)


def _lane_of(model: str) -> str:
    return f"{model} ({LANE_ROLES.get(model, 'unassigned')})"
# No timeout: the prompt stays until the operator answers.
# Announce = system notification (normal, 10s) + voice.
# Decide = zenity radiolist: normal GTK window, needs no keyboard grab,
# so it works even with the app launcher open. Esc/close = deny.


def announce(text: str) -> None:
    lines = max(1, len(text.splitlines()))
    expire_ms = int(max(15000, min(120000, lines * 6000)))
    try:
        subprocess.run(["notify-send", "-u", "normal", "-t", str(expire_ms), "-a", "Tahuti",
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


def _atomic_write(path: Path, data: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(data)
    tmp.rename(path)


def _sweep_stale_dirs(parent: Path, max_age_s: float = 3600) -> None:
    now = time.time()
    for child in parent.iterdir():
        if child.is_dir() and (now - child.stat().st_mtime) > max_age_s:
            shutil.rmtree(child, ignore_errors=True)


def chat_callback(pattern_key: str, description: str, **extra) -> "gate.Verdict":
    rid = uuid.uuid4().hex[:8]
    run_dir = RUN_DIR or APPROVAL_DIR
    run_dir.mkdir(parents=True, exist_ok=True)
    req = run_dir / f"{rid}.req.json"
    _atomic_write(req, json.dumps({"pattern_key": pattern_key,
                                   "description": description,
                                   "extra": extra}, indent=2))
    print(f"APPROVAL_NEEDED {rid} :: {pattern_key} :: {description}", flush=True)
    card = (f"WHO: Tahuti agent · {CURRENT_GOAL}\n"
            f"WHAT: {description}\n"
            f"WHERE: {CURRENT_LANE or 'foreground desktop'}\n"
            f"WHEN: now, step of a max-5 run\n"
            f"HOW: {pattern_key}\n"
            f"DELEGATED TO: {_lane_of(os.environ.get('TAHUTI_MODEL', 'muse-spark-1.1'))}")
    announce(card)
    answer: str | None = None
    try:
        if os.environ.get("TAHUTI_AVATAR_APPROVALS") == "1":
            try:
                answer = _ask_avatar_subprocess(card)
                if answer not in _VALID_VERDICTS:
                    answer = None
            except Exception as exc:
                print(f"AVATAR_APPROVAL_ERROR :: {type(exc).__name__}: {exc}", flush=True)
                answer = None
        if answer is None:
            try:
                answer = _ask_approval_subprocess(card)
            except Exception:
                answer = "deny"
    finally:
        req.unlink(missing_ok=True)
    mapping = {"once": "once", "session": "session",
               "always": "always", "deny": "deny"}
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
    global RUN_DIR
    APPROVAL_DIR.mkdir(parents=True, exist_ok=True)
    _sweep_stale_dirs(APPROVAL_DIR)
    run_id = f"run-{uuid.uuid4().hex[:8]}-{int(time.time())}"
    RUN_DIR = APPROVAL_DIR / run_id
    RUN_DIR.mkdir(parents=True, exist_ok=True)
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
    result = run_loop(text, executor)
    print("RESULT :: " + result, flush=True)
    reply_router.deliver(result, CURRENT_GOAL, CURRENT_LANE)


if __name__ == "__main__":
    main()
