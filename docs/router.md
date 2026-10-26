# Tahuti lane router — determinism, not vibes

Every goal lands in exactly one lane. The router's decision is recorded with
the goal (lane + reason), shown in the TUI, and never silently changed
mid-run. Lanes are enforced by the approval gate's mode-scoped grants: a
grant for one lane never covers another.

## Lanes

### foreground — needs the operator's eyes

Trigger phrases/logic: goal says "show me", "open", "watch", or names a
visible result ("open a terminal and show me the log", "check my email").
Visible window on the real desktop. Screenshots flow back to the model and
the TUI.

### background — safe headless work

Goal needs no eyes and changes nothing structural ("download this file",
"monitor this page", "transcribe that clip", "build in the background").
No visible window required. Runs headless, reports back with artifacts.

### real-chrome — needs the operator's logins

Goal touches anything session-locked (bank, Gmail in browser, shopping,
anything behind his login). Routes to the real Chrome through the existing
extension bridge, where cookies and sessions already live.

HARD RULE: a fresh headless browser is never substituted. Headless means
logged-out, and logged-out means failure dressed as success.

### system-change — mutates the machine

Updates, installs, config writes, service restarts. Always foreground AND
always explicit approval, no session-wide grants, one action at a time.

## Fails closed

No human present — cron run, headless API call, no approval callback
registered — is a hard DENY on every lane. The router cannot override the
gate; it can only pick which grant to ask for.

## Disambiguation

If the goal is ambiguous ("handle my email"), the router asks one short
question (show me vs do it quietly) instead of guessing. One question max —
then it commits.
