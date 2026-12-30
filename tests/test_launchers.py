"""Per-OS Tahuti login launchers: parse what the installer writes."""

import configparser
import plistlib
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from tahuti import launchers

ROOT = Path(__file__).resolve().parents[1]


def test_systemd_unit_starts_the_voice_agent_at_login():
    unit = launchers.systemd_unit_text()
    parsed = configparser.ConfigParser(strict=False, interpolation=None)
    parsed.read_string(unit)
    service = parsed["Service"]
    assert service["ExecStart"].endswith("tahuti/headless.py")
    assert service["Restart"] == "on-failure"
    assert parsed["Install"]["WantedBy"] == "default.target"  # user login
    assert "%h/" in unit and "/home/" not in unit


def test_committed_unit_template_matches_the_generator():
    template = (ROOT / "launchers" / "tahuti-voice.service").read_text()
    assert template == launchers.systemd_unit_text()


def test_launchd_plist_parses_and_starts_at_load(tmp_path):
    plist = launchers.launchd_plist(home=tmp_path)
    assert plist["Label"] == "com.tahuti.voice"
    assert plist["ProgramArguments"][1].endswith("tahuti/headless.py")
    assert plist["RunAtLoad"] is True
    assert plist["KeepAlive"] is True
    assert str(tmp_path) in plist["StandardErrorPath"]
    # round-trip through real plist bytes, not just the dict
    path = launchers.write_launcher("macos", tmp_path / "out", home=tmp_path)
    with path.open("rb") as handle:
        assert plistlib.load(handle)["ProgramArguments"] == plist["ProgramArguments"]


def test_task_scheduler_xml_starts_at_logon_through_wsl(tmp_path):
    path = launchers.write_launcher("windows", tmp_path / "win")
    assert path.name == "tahuti-voice.xml"
    root = ET.fromstring(path.read_bytes())
    find = lambda name: root.find(f".//{{*}}{name}")
    assert find("LogonTrigger").find("{*}Enabled").text == "true"
    assert find("Command").text == "wsl.exe"
    args = find("Arguments").text
    assert "tahuti/headless.py" in args and "$HOME" in args
    assert find("LogonType").text == "InteractiveToken"  # no stored password
    assert find("Enabled").text == "true"
    assert b"C:\\Users\\" not in path.read_bytes()  # no hardcoded user path


def test_write_launcher_handles_all_os_and_refuses_unknown(tmp_path):
    linux = launchers.write_launcher("linux", tmp_path / "linux")
    assert linux.name == "tahuti-voice.service"
    assert "default.target" in linux.read_text()
    mac = launchers.write_launcher("macos", tmp_path / "mac", home=tmp_path)
    assert mac.name == "com.tahuti.voice.plist"
    win = launchers.write_launcher("windows", tmp_path / "win")
    assert win.name == "tahuti-voice.xml"
    with pytest.raises(ValueError):
        launchers.write_launcher("plan9", tmp_path)


def test_installer_scripts_only_write_files():
    for name, forbidden in (
        ("install-systemd.sh", ("systemctl enable", "systemctl start", "daemon-reload")),
        ("install-launchd.sh", ("launchctl load", "launchctl enable", "launchctl kickstart")),
        (
            "install-windows.ps1",
            ("Register-ScheduledTask", "Start-ScheduledTask", "schtasks /create"),
        ),
    ):
        text = (ROOT / "launchers" / name).read_text()
        assert "TAHUTI_LAUNCHER_OUT" in text
        assert "-m tahuti.launchers" in text
        for command in forbidden:
            assert command not in text, f"{name} must not {command}"
