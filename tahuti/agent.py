"""Tahuti agent loop — goal in, lane-routed actions out.

Skeleton. The loop:
  1. Take a goal (voice transcript or text).
  2. Route to exactly one lane (see docs/router.md).
  3. Look → act → look via the cua_* desktop tools until done or denied.
  4. Report back (voice out + TUI).

Every action goes through the shared approval gate and fails closed.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Goal:
    text: str
    lane: str = "undecided"
    reason: str = ""


def route(text: str) -> Goal:
    """Deterministic first pass. Full rules in docs/router.md."""
    t = text.strip().lower()
    if not t:
        return Goal(text=text, lane="undecided", reason="empty goal")
    login_hits = ("bank", "gmail", "logged in", "my account", "checkout", "pay")
    if any(h in t for h in login_hits):
        return Goal(text=text, lane="real-chrome",
                    reason="session-locked target needs the real logged-in Chrome")
    change_hits = ("update", "install", "upgrade", "restart", "config")
    if any(h in t for h in change_hits):
        return Goal(text=text, lane="system-change",
                    reason="mutates the machine: visible + explicit approval")
    show_hits = ("show me", "open", "watch", "look at", "display")
    if any(h in t for h in show_hits):
        return Goal(text=text, lane="foreground",
                    reason="operator needs eyes on the result")
    return Goal(text=text, lane="background",
                reason="no eyes, no logins, no mutation: headless-safe")


def main() -> None:
    import sys
    text = " ".join(sys.argv[1:]) or input("goal> ")
    goal = route(text)
    print(f"lane: {goal.lane} ({goal.reason})")
    print("agent loop: not wired yet — router + bridge verified first.")


if __name__ == "__main__":
    main()
