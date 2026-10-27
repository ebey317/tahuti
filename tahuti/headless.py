"""Headless Tahuti daemon: poll ~/.tahuti/goals, claim, route, run, archive."""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path.home() / "master-ai-cli" / "scripts"))
sys.path.insert(0, str(HERE))

import reply_router  # noqa: E402
from agent import route  # noqa: E402
from loop import run_loop  # noqa: E402
import run_live  # noqa: E402

GOALS = Path.home() / ".tahuti" / "goals"
PARK_DIR = Path.home() / ".tahuti" / "parked"
POLL_S = 2
MAX_RETRY = 3


def _atomic_claim(path: Path) -> Path | None:
    active = path.with_suffix(path.suffix + ".active")
    try:
        path.rename(active)
        return active
    except OSError:
        return None


def _park_avatar() -> None:
    try:
        PARK_DIR.mkdir(parents=True, exist_ok=True)
        for f in HERE.glob("avatar*"):
            shutil.move(str(f), str(PARK_DIR / f.name))
    except Exception:
        pass


def _archive(path: Path, result: str, ok: bool) -> None:
    ext = ".done" if ok else ".failed"
    archive = path.with_suffix(ext)
    try:
        data = json.loads(path.read_text()) if path.exists() else {}
    except Exception:
        data = {}
    data["result"] = result
    data["archived_at"] = time.time()
    tmp = archive.with_suffix(archive.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.rename(archive)
    path.unlink(missing_ok=True)


def _run_goal(active: Path) -> tuple[str, bool]:
    try:
        data = json.loads(active.read_text())
    except Exception as exc:
        return f"parse error: {exc}", False
    goal = data.get("transcript", "")
    run_live.CURRENT_GOAL = goal
    try:
        g = route(goal)
        run_live.CURRENT_LANE = f"{g.lane} ({g.reason})"
    except Exception:
        run_live.CURRENT_LANE = ""
    result = run_loop(goal, run_live.executor)
    ok = not result.startswith("(") and "error" not in result.lower()
    return result, ok


def cycle() -> None:
    GOALS.mkdir(parents=True, exist_ok=True)
    for path in sorted(GOALS.glob("*.json")):
        if path.suffixes != [".json"]:
            continue
        active = _atomic_claim(path)
        if not active:
            continue
        result, ok = _run_goal(active)
        print(f"GOAL {active.name} :: {'OK' if ok else 'FAIL'} :: {result}", flush=True)
        reply_router.deliver(result, run_live.CURRENT_GOAL, run_live.CURRENT_LANE)
        _archive(active, result, ok)


def main() -> None:
    _park_avatar()
    print("Tahuti headless runner started", flush=True)
    while True:
        try:
            cycle()
        except Exception:
            traceback.print_exc()
        time.sleep(POLL_S)


if __name__ == "__main__":
    main()
