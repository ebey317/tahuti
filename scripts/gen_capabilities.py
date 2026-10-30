#!/usr/bin/env python3
"""Generate tahuti/capabilities.json and tahuti/capabilities.md from source.

Parses:
  - tahuti/loop.py for cua_* tool schemas
  - ~/ai-controller/scripts/tahuti_goal_runner.py for file/open tools
  - docs/router.md for lanes
  - docs/models.md for models and lane assignments
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
RUNNER = Path.home() / "ai-controller" / "scripts" / "tahuti_goal_runner.py"


def _normalize_tool(raw: dict, source: str) -> dict:
    """Flatten both loop.py (function nested) and runner (flat) tool shapes."""
    if "function" in raw and isinstance(raw["function"], dict):
        fn = raw["function"]
        return {
            "type": raw.get("type", "function"),
            "name": fn["name"],
            "description": fn["description"],
            "parameters": fn.get("parameters", {}),
            "source": source,
        }
    return {
        "type": raw.get("type", "function"),
        "name": raw["name"],
        "description": raw["description"],
        "parameters": raw.get("parameters", {}),
        "source": source,
    }


def _load_tools(path: Path, name: str, source: str) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    return ast.literal_eval(node.value)
    raise NameError(f"{name} not found in {path}")


def _extract_markdown_sections(path: Path) -> dict:
    sections: dict[str, str] = {}
    current: str | None = None
    buffer: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^###?\s+(.*)", line)
        if m:
            if current:
                sections[current] = "\n".join(buffer).strip()
            current = m.group(1).strip().lower()
            buffer = []
        elif current is not None:
            buffer.append(line)
    if current:
        sections[current] = "\n".join(buffer).strip()
    return sections


def _parse_models_table(path: Path) -> list[dict]:
    models = []
    text = path.read_text(encoding="utf-8")
    in_table = False
    for line in text.splitlines():
        if line.startswith("| # | ID"):
            in_table = True
            continue
        if in_table and line.startswith("|") and "---" not in line:
            cols = [c.strip() for c in line.split("|")]
            if len(cols) >= 5:
                models.append(
                    {
                        "id": cols[2],
                        "aspect": cols[3],
                        "lane_role": cols[4],
                    }
                )
    return models


def _lane_model_map(models: list[dict]) -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = {
        "foreground": [],
        "background": [],
        "real-chrome": [],
        "system-change": [],
    }
    for m in models:
        role = m["lane_role"]
        mid = m["id"]
        if role == "worker":
            mapping["foreground"].append(mid)
            mapping["background"].append(mid)
        elif role == "lead brain":
            mapping["foreground"].append(mid)
        elif role == "checker":
            mapping["background"].append(mid)
    # Keep only tool-capable models in loop lanes; wonder is headless-only.
    mapping["foreground"] = [m for m in mapping["foreground"] if "spark" in m]
    mapping["background"] = list(
        dict.fromkeys([m for m in mapping["background"] if "spark" in m or "wonder" in m])
    )
    return mapping


def _capabilities_md(data: dict) -> str:
    lines = [
        "# Tahuti capabilities",
        "",
        "Generated from the framework source. Do not hand-edit; run "
        "`scripts/gen_capabilities.py` instead.",
        "",
        "## Tools",
        "",
    ]
    for t in data["tools"]:
        req = ", ".join(t["parameters"].get("required", [])) or "none"
        lines.append(f"### `{t['name']}`")
        lines.append(f"- **Source:** {t.get('source', 'unknown')}")
        lines.append(f"- **Description:** {t['description']}")
        lines.append(f"- **Required args:** {req}")
        lines.append("")
    lines.append("## File / app tools")
    lines.append("")
    for t in data["file_tools"]:
        req = ", ".join(t["parameters"].get("required", [])) or "none"
        lines.append(f"### `{t['name']}`")
        lines.append(f"- **Source:** {t.get('source', 'unknown')}")
        lines.append(f"- **Description:** {t['description']}")
        lines.append(f"- **Required args:** {req}")
        lines.append("")
    lines.append("## Lanes")
    lines.append("")
    for lane in data["lanes"]:
        lines.append(f"### `{lane['name']}`")
        lines.append(f"- **Models:** {', '.join(lane['models']) or 'unassigned'}")
        lines.append(f"- **Triggers:** {', '.join(lane['triggers']) or 'fallback'}")
        lines.append(f"- **Description:** {lane['description']}")
        lines.append("")
    lines.append("## Delegation policy")
    lines.append("")
    lines.append(data["delegation"]["policy"])
    lines.append("")
    lines.append("### Rules")
    lines.append("")
    for rule in data["delegation"]["rules"]:
        lines.append(f"- {rule}")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    loop_tools = [
        _normalize_tool(t, "tahuti/loop.py")
        for t in _load_tools(REPO / "tahuti" / "loop.py", "tools", "tahuti/loop.py")
    ]

    file_tools = [
        _normalize_tool(t, "ai-controller/scripts/tahuti_goal_runner.py")
        for t in _load_tools(RUNNER, "FILE_TOOLS", "ai-controller/scripts/tahuti_goal_runner.py")
    ]

    router_sections = _extract_markdown_sections(REPO / "docs" / "router.md")
    lanes = [
        {
            "name": "foreground",
            "description": router_sections.get(
                "foreground — needs the operator's eyes",
                "Operator-visible desktop actions.",
            ),
            "triggers": ["show me", "open", "watch", "look at", "display"],
        },
        {
            "name": "background",
            "description": router_sections.get(
                "background — safe headless work",
                "Headless work with no visible window.",
            ),
            "triggers": ["download", "monitor", "transcribe", "build in the background"],
        },
        {
            "name": "real-chrome",
            "description": router_sections.get(
                "real-chrome — needs the operator's logins",
                "Session-locked sites via the real Chrome bridge.",
            ),
            "triggers": ["bank", "gmail", "logged in", "my account", "checkout", "pay"],
        },
        {
            "name": "system-change",
            "description": router_sections.get(
                "system-change — mutates the machine",
                "Updates, installs, config writes, service restarts.",
            ),
            "triggers": ["update", "install", "upgrade", "restart", "config"],
        },
    ]

    models = _parse_models_table(REPO / "docs" / "models.md")
    lane_models = _lane_model_map(models)
    for lane in lanes:
        lane["models"] = lane_models.get(lane["name"], [])

    delegation = {
        "policy": (
            "Every goal is routed to exactly one lane by tahuti.agent.route. "
            "The loop/runner then offers only the tools permitted for that lane. "
            "The approval gate fails closed: no human present means DENY."
        ),
        "rules": [
            "foreground: visible desktop tools only (screenshot, click, type, key); shell only when output is shown visibly.",
            "background: headless tools only (shell, file read/list, web search); no screenshots.",
            "real-chrome: never substitute a fresh headless browser; use the operator's logged-in Chrome bridge.",
            "system-change: foreground + explicit per-action approval; no session-wide grants.",
            "approval gate denies every lane when no approval callback is registered.",
            "tool-loop duty is limited to muse-spark-1.1/1.2/1.3; muse-wonder-1.0 is checker/planner only.",
        ],
    }

    data = {
        "tools": loop_tools,
        "file_tools": file_tools,
        "lanes": lanes,
        "models": models,
        "delegation": delegation,
    }

    (REPO / "tahuti" / "capabilities.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (REPO / "tahuti" / "capabilities.md").write_text(
        _capabilities_md(data), encoding="utf-8"
    )
    print("Generated tahuti/capabilities.json and tahuti/capabilities.md")


if __name__ == "__main__":
    main()
