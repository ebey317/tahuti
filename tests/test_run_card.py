"""The run card is a surface + approval pane, never a command console."""

from pathlib import Path

CARD = Path(__file__).resolve().parents[1] / "run_card.html"


def test_card_has_mic_status_and_approval_controls():
    html = CARD.read_text(encoding="utf-8")
    assert 'id="status"' in html and 'aria-live="polite"' in html
    assert 'id="micBtn"' in html
    assert 'id="approveBtn"' in html
    assert 'id="declineBtn"' in html


def test_card_listens_for_open_surface_events():
    html = CARD.read_text(encoding="utf-8")
    assert "new EventSource('/events')" in html
    assert "addEventListener('open_surface'" in html
    assert "window.open(url,'_blank','noopener')" in html


def test_card_never_sends_commands_and_never_uses_inner_html():
    html = CARD.read_text(encoding="utf-8")
    assert "innerHTML" not in html
    assert "textContent" in html
    assert "/api/open-surface" in html
    assert "/skills/common-use-ai/decision" in html
    assert "/chat/execute-approved" not in html
    assert "confirm_run" not in html


def test_approval_stays_bound_to_the_event_ids():
    html = CARD.read_text(encoding="utf-8")
    assert "session_id:sid" in html
    assert "turn_id:pending.turn_id" in html
    assert "action_id:pending.action_id" in html
    assert "pending.session_id||pending.action_id" in html
