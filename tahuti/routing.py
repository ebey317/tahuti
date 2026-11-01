"""Routing law — single source of truth for Tahuti lanes and Meta models.

Owner's law:
- lead = muse-spark-1.3 (plans/merges/orchestrates, never loop duty)
- workers = muse-spark-1.1 default, alternating 1.1/1.2 round-robin per turn
- checker = muse-wonder-1.0 medium reasoning (verifies, never tools)
- lane code = 1.1 medium, mechanical = 1.2 low
- reasoning default medium; token floors wonder 200, spark 500
- 1.3 stood down except lead session
"""
from __future__ import annotations

from itertools import cycle
from typing import Literal

# ── Roles ──
LEAD_MODEL = "muse-spark-1.3"
CHECKER_MODEL = "muse-wonder-1.0"
WORKER_MODELS: list[str] = ["muse-spark-1.1", "muse-spark-1.2"]
DEFAULT_WORKER = WORKER_MODELS[0]

ROLES = {
    "lead": {"model": LEAD_MODEL, "duty": "plans/merges/orchestrates", "loop_allowed": False},
    "worker": {"models": WORKER_MODELS, "duty": "terse loop turns", "loop_allowed": True, "default": DEFAULT_WORKER, "rotation": "alternating 1.1/1.2 round-robin per turn"},
    "checker": {"model": CHECKER_MODEL, "duty": "verifies, never tools", "loop_allowed": False},
}

# ── Model table: lane → model + reasoning + floor ──
MODEL_TABLE = {
    "lead":       {"model": LEAD_MODEL,    "reasoning_effort": "medium", "token_floor": 500, "tools": False},
    "code":       {"model": "muse-spark-1.1", "reasoning_effort": "medium", "token_floor": 500, "tools": True},
    "mechanical": {"model": "muse-spark-1.2", "reasoning_effort": "low",    "token_floor": 500, "tools": True},
    "checker":    {"model": CHECKER_MODEL, "reasoning_effort": "medium", "token_floor": 200, "tools": False},
    "worker_default": {"model": DEFAULT_WORKER, "reasoning_effort": "medium", "token_floor": 500, "tools": True},
}

REASONING_EFFORT = {v["model"]: v["reasoning_effort"] for v in MODEL_TABLE.values()}
TOKEN_FLOORS = {v["model"]: v["token_floor"] for v in MODEL_TABLE.values()}
# dedup
REASONING_EFFORT = dict(sorted(set(REASONING_EFFORT.items())))
TOKEN_FLOORS = dict(sorted(set(TOKEN_FLOORS.items())))

# Explicit per spec:
REASONING_EFFORT.update({
    "muse-spark-1.3": "medium",
    "muse-spark-1.1": "medium",
    "muse-spark-1.2": "low",
    "muse-wonder-1.0": "medium",
})
TOKEN_FLOORS.update({
    "muse-spark-1.3": 500,
    "muse-spark-1.1": 500,
    "muse-spark-1.2": 500,
    "muse-wonder-1.0": 200,
})

# ── Rotation policy ──
ROTATION_POLICY = {
    "workers": "round_robin",
    "order": WORKER_MODELS,
    "lead_stood_down_except_lead_session": True,
}

_worker_cycle = cycle(WORKER_MODELS)
_turn = 0

def _next_worker() -> str:
    global _turn
    m = WORKER_MODELS[_turn % len(WORKER_MODELS)]
    _turn += 1
    return m

def reset_rotation() -> None:
    global _turn, _worker_cycle
    _turn = 0
    _worker_cycle = cycle(WORKER_MODELS)

# ── Lane resolver ──
LaneName = Literal["lead", "code", "mechanical", "checker", "worker_default", "background", "foreground"]

MECHANICAL_HINTS = ("click", "type", "screenshot", "desktop", "open", "move", "drag", "browser", "app", "window", "mechanical")
CODE_HINTS = ("code", "fix", "refactor", "implement", "write", "test", "review", "merge", "plan", "doc")
CHECKER_HINTS = ("verify", "check", "audit", "validate", "ensure", "confirm")

def resolve_lane(task: str) -> str:
    """Map a task description to a model id per routing law.

    - checker hints → wonder-1.0
    - mechanical hints → spark-1.2 low
    - code hints → spark-1.1 medium
    - default: round-robin workers (1.1/1.2)
    """
    t = (task or "").lower()
    if any(h in t for h in CHECKER_HINTS):
        return CHECKER_MODEL
    if any(h in t for h in MECHANICAL_HINTS):
        return MODEL_TABLE["mechanical"]["model"]
    if any(h in t for h in CODE_HINTS):
        return MODEL_TABLE["code"]["model"]
    return _next_worker()

def resolve(task: str) -> dict:
    """Full resolution: lane + model + effort + floor."""
    model = resolve_lane(task)
    return {
        "model": model,
        "reasoning_effort": REASONING_EFFORT.get(model, "medium"),
        "token_floor": TOKEN_FLOORS.get(model, 500),
    }

# Back-compat for loop.py rotation
MODELS = WORKER_MODELS
MAX_TOKENS = 500
WONDER_FLOOR = 200
