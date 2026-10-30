# Tahuti capabilities

Generated from the framework source. Do not hand-edit; run `scripts/gen_capabilities.py` instead.

## Tools

### `cua_screenshot`
- **Source:** tahuti/loop.py
- **Description:** Capture the screen as a PNG, returned base64-encoded.
- **Required args:** none

### `cua_left_click`
- **Source:** tahuti/loop.py
- **Description:** Left-click at (x, y) on the desktop.
- **Required args:** x, y

### `cua_right_click`
- **Source:** tahuti/loop.py
- **Description:** Right-click at (x, y) on the desktop.
- **Required args:** x, y

### `cua_move_cursor`
- **Source:** tahuti/loop.py
- **Description:** Move the pointer to (x, y) without clicking.
- **Required args:** x, y

### `cua_type_text`
- **Source:** tahuti/loop.py
- **Description:** Type text into the focused window.
- **Required args:** text

### `cua_press_key`
- **Source:** tahuti/loop.py
- **Description:** Press a named key (Return, Escape, Tab, ctrl+s, ...).
- **Required args:** key

### `cua_run_command`
- **Source:** tahuti/loop.py
- **Description:** Run a shell command on this machine.
- **Required args:** command

## File / app tools

### `read_file`
- **Source:** ai-controller/scripts/tahuti_goal_runner.py
- **Description:** Read a text file at an absolute path and return its contents. Use this to inspect code, logs, notes, or documents. Only paths inside the user's home directory are allowed.
- **Required args:** path

### `list_dir`
- **Source:** ai-controller/scripts/tahuti_goal_runner.py
- **Description:** List the entries in a directory at an absolute path. Use this to explore the workspace. Only paths inside the user's home directory are allowed.
- **Required args:** path

### `write_file`
- **Source:** ai-controller/scripts/tahuti_goal_runner.py
- **Description:** Propose writing content to a file. This tool does NOT write immediately; it creates an approval request in ~/.tahuti/approvals/ for the operator to review. Use this whenever the user asks to create, edit, or overwrite a file.
- **Required args:** path, content

### `open_url`
- **Source:** ai-controller/scripts/tahuti_goal_runner.py
- **Description:** Open a web URL in the default browser NOW (live, no approval needed). Use this whenever the operator asks to open a website, link, or anything on the web. Plain domain names work — https:// is added automatically.
- **Required args:** url

### `open_app`
- **Source:** ai-controller/scripts/tahuti_goal_runner.py
- **Description:** Launch an app NOW (live, no approval needed). Allowed names: chrome (web browser), thunderbird (email), terminal, files (file manager). Anything else is refused by the harness — say it needs approval.
- **Required args:** name

## Lanes

### `foreground`
- **Models:** `muse-spark-1.3`, `muse-spark-1.2`, `muse-spark-1.1`
- **Triggers:** show me, open, watch, look at, display
- **Description:** Trigger phrases/logic: goal says "show me", "open", "watch", or names a
visible result ("open a terminal and show me the log", "check my email").
Visible window on the real desktop. Screenshots flow back to the model and
the TUI.

### `background`
- **Models:** `muse-spark-1.2`, `muse-spark-1.1`, `muse-wonder-1.0`
- **Triggers:** download, monitor, transcribe, build in the background
- **Description:** Goal needs no eyes and changes nothing structural ("download this file",
"monitor this page", "transcribe that clip", "build in the background").
No visible window required. Runs headless, reports back with artifacts.

### `real-chrome`
- **Models:** unassigned
- **Triggers:** bank, gmail, logged in, my account, checkout, pay
- **Description:** Goal touches anything session-locked (bank, Gmail in browser, shopping,
anything behind his login). Routes to the real Chrome through the existing
extension bridge, where cookies and sessions already live.

HARD RULE: a fresh headless browser is never substituted. Headless means
logged-out, and logged-out means failure dressed as success.

### `system-change`
- **Models:** unassigned
- **Triggers:** update, install, upgrade, restart, config
- **Description:** Updates, installs, config writes, service restarts. Always foreground AND
always explicit approval, no session-wide grants, one action at a time.

## Delegation policy

Every goal is routed to exactly one lane by tahuti.agent.route. The loop/runner then offers only the tools permitted for that lane. The approval gate fails closed: no human present means DENY.

### Rules

- foreground: visible desktop tools only (screenshot, click, type, key); shell only when output is shown visibly.
- background: headless tools only (shell, file read/list, web search); no screenshots.
- real-chrome: never substitute a fresh headless browser; use the operator's logged-in Chrome bridge.
- system-change: foreground + explicit per-action approval; no session-wide grants.
- approval gate denies every lane when no approval callback is registered.
- tool-loop duty is limited to muse-spark-1.1/1.2/1.3; muse-wonder-1.0 is checker/planner only.
