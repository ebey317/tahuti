#!/usr/bin/env python3
"""Animated GTK3 approval dialog for Tahuti.

Presents the full approval card with four large, animated buttons:
Approve once / Approve session / Approve always / Deny.

- Button press = visual press feedback + brief success flash on the chosen
  button before the dialog closes.
- Auto-deletes after TIMEOUT_SECS (configurable const at the top); expiry
  returns 'deny'.
- Esc / window close returns 'deny' (fail-closed).
- 'always' triggers a second Yes/No confirm dialog; No -> 'deny'.
- Headless-safe: imports and constructs without a display; run() simply
  returns 'deny' when no X server is available.

Returns one of: 'once' | 'session' | 'always' | 'deny'.
"""

from __future__ import annotations

import os
import sys
import warnings
from pathlib import Path

TIMEOUT_SECS = 120

# GTK3 deprecation noise is not useful in production.
warnings.filterwarnings("ignore", category=DeprecationWarning)

_GTK_AVAILABLE = False
_GTK_ERROR: str | None = None
Gtk = None  # type: ignore
GLib = None  # type: ignore
Gdk = None  # type: ignore

# ── GTK availability probe (fail-soft) ────────────────────────────────
try:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk  # type: ignore

    _GTK_AVAILABLE = True
except Exception as exc:
    _GTK_ERROR = str(exc)
    _GTK_AVAILABLE = False

# ── Theme (reuse the repo's 7-belt palette) ─────────────────────────
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
try:
    from theme import BLACK_BELT, Theme, load_theme
except Exception:
    # Fallback black-belt palette so the dialog still imports if theme.py
    # is ever missing or broken.
    BLACK_BELT = None  # type: ignore

    class Theme:  # type: ignore
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

    def load_theme():  # type: ignore
        return Theme(
            name="black-belt",
            background="#000000",
            surface="#141416",
            text="#fafafa",
            text_secondary="#8e8e96",
            accent="#ff3b30",
            pin="#32d74b",
            border="rgba(255,255,255,0.10)",
        )


def _build_css(theme: Theme) -> bytes:
    accent = getattr(theme, "accent", "#ff3b30")
    return f"""
window {{
    background-color: {getattr(theme, 'background', '#000000')};
}}
#panel {{
    background-color: {getattr(theme, 'surface', '#141416')};
    border: 2px solid {accent};
    border-radius: 16px;
    padding: 18px;
}}
#title {{
    color: {accent};
    font-family: monospace;
    font-size: 14px;
    font-weight: bold;
    margin-bottom: 8px;
}}
#card {{
    color: {getattr(theme, 'text', '#fafafa')};
    font-family: monospace;
    font-size: 12px;
    margin-bottom: 18px;
}}
#card label {{
    color: {getattr(theme, 'text_secondary', '#8e8e96')};
}}
button {{
    background-color: {getattr(theme, 'surface', '#141416')};
    color: {getattr(theme, 'text', '#fafafa')};
    border: 1px solid {getattr(theme, 'border', 'rgba(255,255,255,0.10)')};
    border-radius: 6px;
    font-family: monospace;
    font-size: 12px;
    padding: 10px 16px;
    margin: 4px;
}}
button:hover {{
    background-color: {getattr(theme, 'border', 'rgba(255,255,255,0.10)')};
}}
button.selected {{
    background-color: {accent};
    color: {getattr(theme, 'background', '#000000')};
    border-color: {accent};
}}
button.success {{
    background-color: {getattr(theme, 'pin', '#32d74b')};
    color: {getattr(theme, 'background', '#000000')};
    border-color: {getattr(theme, 'pin', '#32d74b')};
}}
""".encode()


_CSS: bytes = b""
if _GTK_AVAILABLE:
    _CSS = _build_css(load_theme())

# ── Dialog implementation ─────────────────────────────────────────────


class ApproveDialog:
    """Modal approval dialog. Construct with a card string, then call run()."""

    WIDTH = 540
    HEIGHT = 340

    def __init__(self, card: str, *, timeout: int = TIMEOUT_SECS):
        self.card = card
        self.timeout = max(1, timeout)
        self.result = "deny"
        self._window = None
        self._buttons: dict[str, object] = {}
        self._timer_id: int | None = None
        self._closed = False

        if not _GTK_AVAILABLE:
            return

        # If no default display, try DISPLAY=:0 for headless self-tests that
        # have a virtual framebuffer running.
        display = Gdk.Display.get_default()
        if display is None and "DISPLAY" not in os.environ:
            os.environ["DISPLAY"] = ":0"
        try:
            display = Gdk.Display.get_default()
        except Exception:
            display = None
        if display is None:
            return

        self._build_ui()

    def _build_ui(self) -> None:
        self._window = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        self._window.set_title("Tahuti approval")
        self._window.set_default_size(self.WIDTH, self.HEIGHT)
        self._window.set_position(Gtk.WindowPosition.CENTER)
        self._window.set_keep_above(True)
        self._window.set_modal(True)
        self._window.set_skip_taskbar_hint(True)
        self._window.set_destroy_with_parent(True)

        self._window.add_events(Gdk.EventMask.KEY_PRESS_MASK)
        self._window.connect("delete-event", self._on_close)
        self._window.connect("key-press-event", self._on_key_press)

        screen = self._window.get_screen()
        provider = Gtk.CssProvider()
        provider.load_from_data(_CSS)
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.set_name("panel")
        self._window.add(panel)

        title = Gtk.Label(label="TAHUTI APPROVAL REQUIRED")
        title.set_name("title")
        title.set_xalign(0.0)
        panel.pack_start(title, False, False, 0)

        card_label = Gtk.Label(label=self.card)
        card_label.set_name("card")
        card_label.set_xalign(0.0)
        card_label.set_yalign(0.0)
        card_label.set_line_wrap(True)
        card_label.set_line_wrap_mode(2)  # PANGO_WRAP_WORD_CHAR
        panel.pack_start(card_label, True, True, 0)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        btn_box.set_halign(Gtk.Align.CENTER)
        btn_box.set_valign(Gtk.Align.END)
        btn_box.set_margin_top(8)
        btn_box.set_homogeneous(True)
        panel.pack_start(btn_box, False, False, 0)

        labels = {
            "once": "Approve once",
            "session": "Approve session",
            "always": "Approve always",
            "deny": "Deny",
        }
        for key, label in labels.items():
            btn = Gtk.Button(label=label)
            btn.set_can_focus(False)
            btn.connect("clicked", self._on_clicked, key)
            btn_box.pack_start(btn, True, True, 0)
            self._buttons[key] = btn

    def _on_close(self, _widget, _event) -> bool:
        self._finish("deny")
        return True  # stop default destroy; we destroy explicitly

    def _on_key_press(self, _widget, event) -> bool:
        if event.keyval == Gdk.KEY_Escape:
            self._finish("deny")
            return True
        return False

    def _on_clicked(self, button: Gtk.Button, key: str) -> None:
        if self._closed:
            return
        self._animate_choice(button, key)

    def _animate_choice(self, button: Gtk.Button, key: str) -> None:
        ctx = button.get_style_context()
        ctx.add_class("selected")
        GLib.timeout_add(120, self._flash_success, button, key)

    def _flash_success(self, button: Gtk.Button, key: str) -> bool:
        if self._closed:
            return False
        ctx = button.get_style_context()
        ctx.remove_class("selected")
        ctx.add_class("success")
        GLib.timeout_add(180, self._after_flash, key)
        return False

    def _after_flash(self, key: str) -> bool:
        if self._closed:
            return False
        if key == "always":
            self._confirm_always()
        else:
            self._finish(key)
        return False

    def _confirm_always(self) -> None:
        confirm = Gtk.MessageDialog(
            parent=self._window,
            flags=Gtk.DialogFlags.MODAL,
            type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            message_format="Grant ALWAYS approval for this run?",
        )
        confirm.set_title("Confirm always approval")
        confirm.format_secondary_text("This will persist for the remainder of the run.")
        response = confirm.run()
        confirm.destroy()
        if response == Gtk.ResponseType.YES:
            self._finish("always")
        else:
            self._finish("deny")

    def _finish(self, verdict: str) -> None:
        if self._closed:
            return
        self._closed = True
        self.result = verdict
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None
        if self._window is not None:
            self._window.destroy()
            self._window = None
        Gtk.main_quit()

    def run(self) -> str:
        """Show the dialog modally and return the chosen verdict."""
        if not _GTK_AVAILABLE or self._window is None:
            return "deny"
        self._window.show_all()
        self._timer_id = GLib.timeout_add_seconds(self.timeout, self._on_timeout)
        Gtk.main()
        return self.result

    def _on_timeout(self) -> bool:
        if not self._closed:
            self._finish("deny")
        return False


def ask_approval(card: str, *, timeout: int = TIMEOUT_SECS) -> str:
    """Run the approval dialog and return 'once'|'session'|'always'|'deny'."""
    dialog = ApproveDialog(card, timeout=timeout)
    return dialog.run()


# ── Self-test / CLI entrypoint ────────────────────────────────────────


def _selftest() -> int:
    print("import ok")
    card = (
        "WHO: Tahuti agent\n"
        "WHAT: self-test construct\n"
        "WHERE: local\n"
        "WHEN: now\n"
        "HOW: import + build widgets\n"
        "DELEGATED TO: test harness"
    )
    dialog = ApproveDialog(card)
    if dialog._window is None:
        print(
            "SKIP: no GTK display available; headless-safe construct ok"
            + (f" ({_GTK_ERROR})" if _GTK_ERROR else "")
        )
    else:
        print("construct ok (display available)")
        assert len(dialog._buttons) == 4, "expected four action buttons"
        for key in ("once", "session", "always", "deny"):
            assert key in dialog._buttons, f"missing button {key}"
    print("selftest PASS")
    return 0


def _read_card(argv: list[str]) -> str:
    """Read approval card from a file path in argv or from stdin."""
    if len(argv) > 1:
        path = Path(argv[1])
        if path.is_file():
            return path.read_text()
    return sys.stdin.read()


def _ask_cli(argv: list[str]) -> int:
    """--ask entrypoint: read card, run dialog, print verdict to stdout."""
    card = _read_card(argv)
    print(ask_approval(card))
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(_selftest())
    if "--ask" in sys.argv:
        raise SystemExit(_ask_cli(sys.argv[sys.argv.index("--ask") + 1 :]))
    card = sys.argv[1] if len(sys.argv) > 1 else (
        "WHO: Tahuti agent\n"
        "WHAT: open calculator\n"
        "WHERE: desktop\n"
        "WHEN: now\n"
        "HOW: run_command\n"
        "DELEGATED TO: muse-spark-1.1"
    )
    print(ask_approval(card))
