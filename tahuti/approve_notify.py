"""Single-surface approval: one system notification carries the whole card.

ask_approval(title, card, timeout=...) -> 'once' | 'session' | 'always' | 'deny'.
Four action buttons on the notification itself. No timeout, no second
window. Closed/dismissed/monitor-EOF -> 'deny' (fail closed).
The timeout parameter is kept for compatibility but is ignored: the card
stays up until the owner answers.
Pure stdlib; talks to org.freedesktop.Notifications via gdbus.
"""

from __future__ import annotations

import os
import re
import subprocess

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
    ignored: approval notifications never self-dismiss.
    """
    del timeout  # ignored: cards stay up until answered
    nid = _notify_id(title, card)
    if nid is None:
        return "deny"
    try:
        mon = subprocess.Popen(MON, stdout=subprocess.PIPE, text=True, env=ENV)
    except Exception:
        return "deny"
    assert mon.stdout is not None
    try:
        for line in mon.stdout:
            if f"uint32 {nid}" not in line:
                continue
            if "ActionInvoked" in line:
                m = re.search(r"'(\w+)'", line)
                key = m.group(1) if m else ""
                verdict = key if key in ("once", "session", "always", "deny") else "deny"
                try:  # close the card: a answered prompt must not linger
                    subprocess.run(CLOSE + [f"uint32 {nid}"],
                                   capture_output=True, timeout=10, env=ENV)
                except Exception:
                    pass
                return verdict
            if "NotificationClosed" in line:
                return "deny"
    except Exception:
        return "deny"
    finally:
        try:
            mon.kill()
        except Exception:
            pass
    return "deny"
