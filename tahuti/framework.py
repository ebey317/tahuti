"""Tahuti ↔ Sensei framework handshake.

Reads Sensei's skill registry + MCP catalog + routing_law at startup
and exposes framework.tools/skills/lanes for the loop to merge into
capabilities + system prompt.

No live-service restarts, no behavior change beyond prompt enrichment.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

# Paths
SENSEI_REPO = Path.home() / "master-ai-cli"
SENSEI_SCRIPTS = SENSEI_REPO / "scripts"
MCP_CATALOG = Path.home() / ".master_ai_mcp" / "servers.json"
SENSEI_HOME_SKILLS = Path.home() / ".sensei" / "skills"
OPTIONAL_SKILLS = Path.home() / "optional-skills"  # legacy location check
# Sensei's skill registry logic scans home + project; we mirror it

def _load_mcp_catalog() -> dict[str, Any]:
    try:
        if not MCP_CATALOG.exists():
            return {}
        data = json.loads(MCP_CATALOG.read_text())
        return data.get("servers", {})
    except Exception:
        return {}

def _load_skills() -> dict[str, Any]:
    """Scan Sensei skills via skill_registry if importable, else filesystem."""
    try:
        sys.path.insert(0, str(SENSEI_SCRIPTS))
        from skill_registry import scan_skills  # type: ignore

        cmds = scan_skills()
        # scan_skills returns /name -> {description, path, source}
        return cmds
    except Exception:
        pass

    # Fallback filesystem scan
    skills: dict[str, Any] = {}
    for base in [SENSEI_HOME_SKILLS, Path.home() / ".sensei" / "skills" / "installed"]:
        if not base.exists():
            continue
        for skill_dir in base.iterdir():
            if not skill_dir.is_dir() or skill_dir.name.startswith("."):
                continue
            manifest = None
            for mf_name in ("skill.json", "skill.yaml", "SKILL.md"):
                fp = skill_dir / mf_name
                if fp.exists():
                    manifest = mf_name
                    break
            if manifest:
                skills[f"/{skill_dir.name}"] = {
                    "name": skill_dir.name,
                    "path": str(skill_dir),
                    "source": "home",
                }
    return skills

def _load_routing_law() -> dict[str, Any]:
    """Load routing_law from Sensei then Tahuti (Sensei wins if both)."""
    law: dict[str, Any] = {}
    # Try Sensei's routing_law
    try:
        sys.path.insert(0, str(SENSEI_REPO))
        import routing_law as sensei_law  # type: ignore

        law["sensei"] = {
            "lead_model": getattr(sensei_law, "LEAD_MODEL", None),
            "checker_model": getattr(sensei_law, "CHECKER_MODEL", None),
            "worker_models": getattr(sensei_law, "WORKER_MODELS", []),
            "model_table": getattr(sensei_law, "MODEL_TABLE", {}),
            "roles": getattr(sensei_law, "ROLES", {}),
        }
    except Exception as e:
        law["sensei_error"] = str(e)

    # Tahuti's own routing
    try:
        from tahuti.routing import (  # type: ignore
            CHECKER_MODEL,
            LEAD_MODEL,
            MODEL_TABLE,
            ROLES,
            ROTATION_POLICY,
            WORKER_MODELS,
        )

        law["tahuti"] = {
            "lead_model": LEAD_MODEL,
            "checker_model": CHECKER_MODEL,
            "worker_models": WORKER_MODELS,
            "model_table": MODEL_TABLE,
            "roles": ROLES,
            "rotation_policy": ROTATION_POLICY,
        }
    except Exception:
        try:
            from routing import (  # type: ignore
                CHECKER_MODEL,
                LEAD_MODEL,
                MODEL_TABLE,
                ROLES,
                WORKER_MODELS,
            )

            law["tahuti"] = {
                "lead_model": LEAD_MODEL,
                "checker_model": CHECKER_MODEL,
                "worker_models": WORKER_MODELS,
                "model_table": MODEL_TABLE,
                "roles": ROLES,
            }
        except Exception as e:
            law["tahuti_error"] = str(e)

    return law

def _load_capabilities_json() -> dict[str, Any]:
    try:
        cap_path = HERE / "capabilities.json"
        if cap_path.exists():
            return json.loads(cap_path.read_text())
    except Exception:
        pass
    return {}

# ── Public surface ──────────────────────────────────────

_mcp_servers = _load_mcp_catalog()
_skill_map = _load_skills()
_routing = _load_routing_law()
_cap = _load_capabilities_json()

# tools: merge MCP tool names + capabilities.json tools
_mcp_tools: list[str] = []
for _srv_name, _srv in _mcp_servers.items():
    _mcp_tools.extend(_srv.get("tool_names", []))

_cap_tools = [t.get("name") for t in _cap.get("tools", [])] + [t.get("name") for t in _cap.get("file_tools", [])]

# de-dupe preserve order
_seen = set()
tools: list[str] = []
for _n in _cap_tools + _mcp_tools:
    if _n and _n not in _seen:
        _seen.add(_n)
        tools.append(_n)

# skills: names from registry
skills: list[str] = sorted(_skill_map.keys())

# lanes: from capabilities.json + routing table keys
_lanes_cap = [_lane.get("name") for _lane in _cap.get("lanes", [])]
_lanes_routing = []
for src in ("sensei", "tahuti"):
    tbl = _routing.get(src, {}).get("model_table", {})
    _lanes_routing.extend(tbl.keys())
lanes: list[str] = sorted(set(_lanes_cap + _lanes_routing))

# Full raw exposure
mcp_servers: dict[str, Any] = _mcp_servers
skill_map: dict[str, Any] = _skill_map
routing_law: dict[str, Any] = _routing
capabilities_raw: dict[str, Any] = _cap

def system_prompt_fragment() -> str:
    """Compact fragment to merge into SYSTEM prompt."""
    parts = []
    if tools:
        parts.append(f"sensei_tools=[{', '.join(tools[:40])}]")
    if skills:
        parts.append(f"sensei_skills=[{', '.join(skills[:30])}]")
    if lanes:
        parts.append(f"lanes=[{', '.join(lanes)}]")
    # routing hint
    lead = _routing.get("sensei", {}).get("lead_model") or _routing.get("tahuti", {}).get("lead_model", "")
    workers = _routing.get("sensei", {}).get("worker_models") or _routing.get("tahuti", {}).get("worker_models", [])
    if lead or workers:
        parts.append(f"routing: lead={lead} workers={','.join(workers)}")
    # MCP servers enabled
    enabled_servers = [k for k, v in _mcp_servers.items() if v.get("enabled")]
    if enabled_servers:
        parts.append(f"mcp_servers=[{', '.join(enabled_servers)}]")
    if not parts:
        return ""
    return " FRAMEWORK: " + " | ".join(parts)

def as_dict() -> dict[str, Any]:
    return {
        "tools": tools,
        "skills": skills,
        "lanes": lanes,
        "mcp_servers": mcp_servers,
        "skill_map": skill_map,
        "routing_law": routing_law,
    }
