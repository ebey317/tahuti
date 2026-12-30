"""Generate Tahuti voice-agent launchers for Linux and macOS.

Writing a file is the only action here. Nothing is installed, enabled, loaded,
or started: the operator decides that separately. No key material is read or
written — environment files stay outside the generated launchers.
"""

from __future__ import annotations

import argparse
import plistlib
import xml.etree.ElementTree as ET
from pathlib import Path

AGENT = "headless.py"  # tahuti/headless.py — the voice + goal-queue daemon
SERVICE_NAME = "tahuti-voice.service"
PLIST_NAME = "com.tahuti.voice.plist"
TASK_NAME = "tahuti-voice.xml"
TASK_NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"


def systemd_unit_text() -> str:
    """systemd --user unit, portable via %h (the invoking user's home)."""
    return f"""[Unit]
Description=Tahuti voice agent (login)
After=network.target graphical-session.target
Wants=graphical-session.target

[Service]
Type=simple
Environment=AI_CONTROLLER_DIR=%h/ai-controller
EnvironmentFile=-%h/.config/ai-controller/config.env
EnvironmentFile=-%h/.hermes/.env
ExecStart=%h/ai-controller/.venv/bin/python3 %h/ai-controller/tahuti/{AGENT}
WorkingDirectory=%h/ai-controller
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=default.target
"""


def launchd_plist(home: str | Path | None = None) -> dict:
    """launchd agent dict for the same daemon, with absolute user paths."""
    root = Path(home or Path.home())
    repo = root / "ai-controller"
    python = repo / ".venv" / "bin" / "python3"
    logs = root / ".tahuti" / "logs"
    return {
        "Label": "com.tahuti.voice",
        "ProgramArguments": [str(python), str(repo / "tahuti" / AGENT)],
        "WorkingDirectory": str(repo),
        "RunAtLoad": True,
        "KeepAlive": True,
        "StandardOutPath": str(logs / "voice.out.log"),
        "StandardErrorPath": str(logs / "voice.err.log"),
    }


def task_scheduler_xml() -> bytes:
    """Task Scheduler XML with a logon trigger that runs the agent inside WSL.

    Native Windows cannot run Tahuti yet; WSL2 runs today's code nearly as-is,
    so the action calls wsl.exe and uses $HOME inside the distro. No password
    is stored — the task runs with the interactive user's token.
    """
    ET.register_namespace("", TASK_NS)

    def tag(name: str) -> str:
        return f"{{{TASK_NS}}}{name}"

    task = ET.Element(tag("Task"), {"version": "1.2"})
    registration = ET.SubElement(task, tag("RegistrationInfo"))
    ET.SubElement(registration, tag("Description")).text = (
        "Tahuti voice agent — starts at logon inside WSL"
    )

    triggers = ET.SubElement(task, tag("Triggers"))
    logon = ET.SubElement(triggers, tag("LogonTrigger"))
    ET.SubElement(logon, tag("Enabled")).text = "true"

    principals = ET.SubElement(task, tag("Principals"))
    principal = ET.SubElement(principals, tag("Principal"), {"id": "Author"})
    ET.SubElement(principal, tag("LogonType")).text = "InteractiveToken"
    ET.SubElement(principal, tag("RunLevel")).text = "LeastPrivilege"

    settings = ET.SubElement(task, tag("Settings"))
    for name, value in (
        ("Enabled", "true"),
        ("Hidden", "false"),
        ("StartWhenAvailable", "true"),
        ("ExecutionTimeLimit", "PT0S"),
    ):
        ET.SubElement(settings, tag(name)).text = value

    actions = ET.SubElement(task, tag("Actions"))
    execute = ET.SubElement(actions, tag("Exec"))
    ET.SubElement(execute, tag("Command")).text = "wsl.exe"
    ET.SubElement(execute, tag("Arguments")).text = (
        "-e bash -lc 'cd \"$HOME/ai-controller\" && "
        f"exec .venv/bin/python3 tahuti/{AGENT}'"
    )
    return ET.tostring(task, encoding="utf-16", xml_declaration=True)


def write_launcher(os_name: str, out_dir: str | Path, home: str | Path | None = None) -> Path:
    """Write exactly one launcher file into out_dir and return its path."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    if os_name == "linux":
        path = target / SERVICE_NAME
        path.write_text(systemd_unit_text(), encoding="utf-8")
        return path
    if os_name == "macos":
        path = target / PLIST_NAME
        payload = plistlib.dumps(launchd_plist(home), sort_keys=True)
        path.write_bytes(payload)
        return path
    if os_name == "windows":
        path = target / TASK_NAME
        path.write_bytes(task_scheduler_xml())
        return path
    raise ValueError(f"unsupported os: {os_name}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Write a Tahuti voice-agent launcher")
    parser.add_argument("--os", required=True, choices=("linux", "macos", "windows"))
    parser.add_argument("--out", required=True, help="directory to write the file into")
    parser.add_argument("--home", default=None, help="override home for macOS paths")
    args = parser.parse_args(argv)
    try:
        path = write_launcher(args.os, args.out, args.home)
    except ValueError as exc:
        parser.error(str(exc))
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
