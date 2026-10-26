"""Single-surface approval: one system notification carries the whole card.

ask_approval(title, card, timeout=...) -> 'once' | 'session' | 'always' | 'deny'.
Four action buttons on the notification itself. Cards auto-delete after a
timeout and non-answer = deny (no work happens). Esc/close/EOF -> 'deny'
(fail closed). The timeout parameter is kept for compatibility but is ignored;
use TAHUTI_APPROVAL_TIMEOUT to override the default 120 s.
Pure stdlib; talks to org.freedesktop.Notifications via gdbus.
"""

from __future__ import annotations

import os
import re
import subprocess
import threading

AUTO_DISMISS_SECS = 120

ENV = {**os.environ, "DISPLAY": ":0"}
BUS = ["gdbus", "call", "--session", "--dest",
       "org.freedesktop.Notifications", "--object-path",
       "/org/freedesktop/Notifications",
       "--method", "org.freedesktop.Notifications.Notify"]
CLOSE = ["gdbus", "call", "--session", "--dest",
         "org.freedesktop.Notifications", "--object-path",
         "/org/freedesktop/Notifications",
         "--method", "org.freedesktop.Notifications.CloseNotification"]
MON = ["gdbus", "monitor", "--session", "--dest",
       "org.freedesktop.Notifications", "--object-path",
       "/org/freedesktop/Notifications"]


def _approval_timeout() -> int:
    """Return auto-dismiss seconds, respecting TAHUTI_APPROVAL_TIMEOUT."""
    env = os.environ.get("TAHUTI_APPROVAL_TIMEOUT")
    if env:
        try:
            v = int(env)
            if v > 0:
                return v
        except ValueError:
            pass
    return AUTO_DISMISS_SECS


def _dismiss(nid: int, mon: subprocess.Popen, answered: threading.Event) -> None:
    """Expiry path: close the card and kill the monitor so ask_approval returns deny."""
    if answered.is_set():
        return
    try:
        subprocess.run(CLOSE + [f"uint32 {nid}"],
                       capture_output=True, timeout=10, env=ENV)
    except Exception:
        pass
    try:
        mon.kill()
    except Exception:
        pass


def _notify_id(title: str, card: str) -> int | None:
    # gdbus needs explicit GVariant types; bare values print usage text.
    body = card.replace("'", "’")
    actions = ("@as ['once', 'Approve once', 'session', "
               "'Approve session', 'always', 'Approve always', "
               "'deny', 'Deny']")
    hints = "@a{sv} {'urgency': <byte 2>, 'resident': <true>}"
    try:
        p = subprocess.run(
            BUS + ["'Tahuti'", "uint32 0", "''", f"'{title}'",
                   f"'{body}'", actions, hints, "int32 -1"],
            capture_output=True, text=True, timeout=15, env=ENV)
        m = re.search(r"uint32 (\d+)", p.stdout or "")
        return int(m.group(1)) if m else None
    except Exception:
        return None


def announce_card(title: str, card: str) -> int | None:
    """Fire-and-forget detail ping. No reply collected, nothing to close."""
    return _notify_id(title, card)


def ask_approval(title: str, card: str, timeout: int | None = None) -> str:
    """Block on the notification monitor until the owner answers.

    The timeout argument is accepted for backward compatibility but is
    ignored; approval notifications auto-dismiss after
    TAHUTI_APPROVAL_TIMEOUT seconds (default 120).
    """
    del timeout  # ignored: env-controlled auto-dismiss
    nid = _notify_id(title, card)
    if nid is None:
        return "deny"
    try:
        mon = subprocess.Popen(MON, stdout=subprocess.PIPE, text=True, env=ENV)
    except Exception:
        return "deny"
    assert mon.stdout is not None
    answered = threading.Event()
    timer = threading.Timer(_approval_timeout(), _dismiss, args=(nid, mon, answered))
    timer.daemon = True
    timer.start()
    try:
        for line in mon.stdout:
            if f"uint32 {nid}" not in line:
                continue
            if "ActionInvoked" in line:
                m = re.search(r"'(\w+)'", line)
                key = m.group(1) if m else ""
                verdict = key if key in ("once", "session", "always", "deny") else "deny"
                answered.set()
                timer.cancel()
                try:  # close the card: a answered prompt must not linger
                    subprocess.run(CLOSE + [f"uint32 {nid}"],
                                   capture_output=True, timeout=10, env=ENV)
                except Exception:
                    pass
                return verdict
            if "NotificationClosed" in line:
                answered.set()
                return "deny"
    except Exception:
        return "deny"
    finally:
        try:
            timer.cancel()
        except Exception:
            pass
        try:
            mon.kill()
        except Exception:
            pass
    return "deny"
