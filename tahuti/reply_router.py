"""Reply router: decide how to deliver a Tahuti result.

- Visible / interactive lanes -> voice announcement.
- Background / textual lanes -> LibreOffice Writer email from a template
  (business or personal).

The email path fills the template placeholder with the result body, saves a
concrete .odt under ~/.tahuti/drafts/, and opens it in Writer so the operator
can edit and send.
"""
from __future__ import annotations

import base64
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TEMPLATES = HERE / "templates"
DRAFTS = Path.home() / ".tahuti" / "drafts"
ANNOUNCE = ROOT / "scripts" / "announce.py"
SYS_PYTHON3 = "/usr/bin/python3"

BUSINESS_WORDS = (
    "business", "work", "client", "professional", "invoice", "meeting",
    "job", "colleague", "boss", "contract", "quote", "offer", "career",
    "company", "vendor", "payment", "project", "deadline", "schedule",
)
PERSONAL_WORDS = (
    "personal", "friend", "family", "mom", "dad", "love", "birthday",
    "party", "weekend", "hi", "hello", "thanks", "note", "catch up",
    "invitation", "wedding", "vacation", "holiday",
)


def _email_kind(goal: str) -> str:
    g = goal.lower()
    business = sum(1 for w in BUSINESS_WORDS if w in g)
    personal = sum(1 for w in PERSONAL_WORDS if w in g)
    return "personal" if personal > business else "business"


def classify(result: str, goal: str, lane: str) -> str:
    """Return one of: voice, email-business, email-personal."""
    g = (goal or result or "").lower()
    lane_l = (lane or "").lower()

    # Visible / interactive / mutation lanes need immediate voice feedback.
    if any(tag in lane_l for tag in ("foreground", "system-change", "real-chrome")):
        return "voice"

    # Background work that produced text is delivered as email by default.
    if "background" in lane_l:
        return f"email-{_email_kind(g)}"

    # Fallback: explicit email/draft language -> email, otherwise voice.
    if any(w in g for w in ("email", "draft", "write", "compose", "letter", "message")):
        return f"email-{_email_kind(g)}"
    return "voice"


def _fill_template(template: Path, body: str, out: Path) -> None:
    """Use the system python3 (which has odfpy) to fill an .ott template."""
    script = textwrap.dedent(
        f"""
        import base64
        from pathlib import Path
        from odf import opendocument
        from odf.text import P

        template = Path({template!r})
        out = Path({out!r})
        body = base64.b64decode({base64.b64encode(body.encode()).decode()}).decode("utf-8")

        doc = opendocument.load(str(template))
        placeholder_seen = False
        for p in doc.text.getElementsByType(P):
            txt = str(p)
            if "[Compose the" in txt or "replace this paragraph" in txt:
                style = p.getAttribute("stylename")
                parent = p.parentNode
                lines = body.splitlines() or ["(no result)"]
                for line in lines:
                    np = P(stylename=style if not placeholder_seen else "BodyText")
                    np.addText(line)
                    parent.insertBefore(np, p)
                    placeholder_seen = True
                parent.removeChild(p)
                break

        if not placeholder_seen:
            p = P(text=body, stylename="BodyText")
            doc.text.addElement(p)

        out.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(out))
        """
    )
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(script)
        script_path = Path(f.name)
    try:
        subprocess.run([SYS_PYTHON3, str(script_path)], check=True, timeout=30)
    finally:
        script_path.unlink(missing_ok=True)


def deliver(result: str, goal: str, lane: str = "") -> None:
    """Deliver `result` by voice or by opening a filled email template."""
    mode = classify(result, goal, lane)
    text = result or "(no result)"

    if mode == "voice":
        try:
            subprocess.run(
                [os.environ.get("TAHUTI_PYTHON", sys.executable if "sys" in globals() else "python3"), str(ANNOUNCE), text],
                timeout=30,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
        return

    kind = mode.split("-", 1)[1]  # business or personal
    template = TEMPLATES / f"{kind}.ott"
    if not template.exists():
        # Nothing to open; fall back to voice so the result is not lost.
        deliver(text, goal, "foreground")
        return

    slug = "".join(c if c.isalnum() else "_" for c in (goal or kind))[:40] or kind
    draft = DRAFTS / f"{kind}_{slug}.odt"
    try:
        _fill_template(template, text, draft)
    except Exception as exc:
        print(f"REPLY_ROUTER_FILL_ERROR :: {type(exc).__name__}: {exc}", flush=True)
        draft = template  # open the empty template as a last resort

    try:
        subprocess.Popen(
            ["libreoffice", "--writer", str(draft)],
            env={**os.environ, "DISPLAY": ":0"},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception as exc:
        print(f"REPLY_ROUTER_OPEN_ERROR :: {type(exc).__name__}: {exc}", flush=True)


if __name__ == "__main__":
    import sys
    sample_result = " ".join(sys.argv[1:]) or "This is a test delivery."
    deliver(sample_result, "test delivery", "background")
