"""active_model.py — SSOT for pinned model + capability-lock declaration.

Same file both frameworks read: ~/.master_ai_active_model
Empty = per-component defaults.

Owner exception: pinned governs everything EXCEPT capability-locked features
(e.g. STT=Groq Whisper). Those are declared here and visible in readout.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

ACTIVE_MODEL_FILE = Path.home() / ".master_ai_active_model"
PIN_ENV = "MASTER_AI_ACTIVE_MODEL"

CAPABILITY_LOCKS: dict[str, dict[str, str]] = {
    "stt": {
        "required_model": "whisper-large-v3-turbo",
        "provider": "groq",
        "required_key": "GROQ_API_KEY",
        "reason": "only voice model wired (Groq Whisper STT)",
        "wired_impl": "scripts/voice_bridge.py GROQ_STT_URL",
        "governed_by_pin": "no",
    },
    "voice_transcribe": {
        "required_model": "whisper-large-v3-turbo",
        "provider": "groq",
        "required_key": "GROQ_API_KEY",
        "reason": "only voice model wired",
        "wired_impl": "scripts/voice_bridge.py",
        "governed_by_pin": "no",
    },
    "tts_edge": {
        "required_model": "en-US-AriaNeural / piper fallback",
        "provider": "edge_tts",
        "required_key": "",
        "reason": "only TTS wired",
        "wired_impl": "scripts/tts_control.py",
        "governed_by_pin": "no",
    },
}

def get_raw() -> str:
    env = os.environ.get(PIN_ENV, "").strip()
    if env:
        return env
    try:
        if ACTIVE_MODEL_FILE.exists():
            return ACTIVE_MODEL_FILE.read_text(encoding="utf-8", errors="ignore").strip()
    except Exception:
        pass
    return ""

def _is_meta_model(m: str) -> bool:
    return m.startswith("muse-") or m.startswith("sam-") or m in (
        "muse-spark-1.1", "muse-spark-1.2", "muse-spark-1.3", "muse-wonder-1.0"
    )

def get_pinned_for_tahuti() -> str:
    """Meta-applicable pin, or empty = per-component default (respects pin law)."""
    # ENV override for Tahuti explicit testing
    tah_env = os.environ.get("TAHUTI_MODEL", "").strip()
    if tah_env:
        return tah_env
    raw = get_raw()
    if not raw:
        return ""
    if _is_meta_model(raw):
        return raw
    return ""

def get_capability_locks_status() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for feat, meta in CAPABILITY_LOCKS.items():
        entry = dict(meta)
        key = meta.get("required_key", "")
        if key:
            present = bool(os.environ.get(key, "").strip())
            if not present:
                for p in [
                    Path.home() / ".master_ai_keys",
                    Path.home() / "Desktop/Projects/keychain/master_ai_keys",
                ]:
                    try:
                        if p.exists() and key in p.read_text():
                            present = True
                            break
                    except Exception:
                        pass
            entry["key_present"] = present
        else:
            entry["key_present"] = True
        entry["active"] = True
        out[feat] = entry
    return out

def get_status_line() -> str:
    raw = get_raw()
    if not raw:
        base = "model=auto"
    else:
        tah = get_pinned_for_tahuti()
        if tah:
            base = f"model={raw} tahuti={tah}"
        else:
            base = f"model={raw} tahuti=per-component default"
    locks = ",".join(sorted(CAPABILITY_LOCKS.keys()))
    return f"{base} | locks=[{locks}]"

def get_visible_readout() -> dict[str, Any]:
    raw = get_raw()
    return {
        "active_model_file": str(ACTIVE_MODEL_FILE),
        "pinned_raw": raw,
        "pinned_for_tahuti": get_pinned_for_tahuti() or None,
        "effective_tahuti": get_pinned_for_tahuti() or "auto (per-component default)",
        "status_line": get_status_line(),
        "capability_locks": get_capability_locks_status(),
        "pin_governs": "everything except declared capability_locks",
    }

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Tahuti active model SSOT")
    ap.add_argument("--status-line", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--raw", action="store_true")
    args = ap.parse_args()
    if args.status_line:
        print(get_status_line())
    elif args.json:
        print(json.dumps(get_visible_readout(), indent=2))
    elif args.raw:
        print(get_raw())
    else:
        print(get_status_line())
