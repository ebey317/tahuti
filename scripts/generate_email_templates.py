#!/usr/bin/env python3
"""Generate business and personal email .ott templates under tahuti/templates/."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from odf import opendocument
from odf.draw import Frame, TextBox
from odf.style import (
    Footer,
    FooterStyle,
    Header,
    HeaderStyle,
    MasterPage,
    PageLayout,
    PageLayoutProperties,
    ParagraphProperties,
    Style,
    TextProperties,
)
from odf.text import P, Span


ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "tahuti" / "templates"


def _style_name(kind: str, label: str) -> str:
    return f"{kind}-{label}"


def _make_template(name: str, header_title: str, header_sub: str,
                   footer_left: str, body_prompt: str,
                   accent: str = "#1a3c6c") -> Path:
    TEMPLATES.mkdir(parents=True, exist_ok=True)
    doc = opendocument.OpenDocumentText()

    # Page layout
    pl = PageLayout(name="PL-Email")
    pl.addElement(PageLayoutProperties(marginleft="1in", marginright="1in",
                                        margintop="0.9in", marginbottom="0.9in",
                                        pageheight="11in", pagewidth="8.5in"))
    doc.automaticstyles.addElement(pl)

    # Master page with header/footer
    mp = MasterPage(name="MP-Email", pagelayoutname=pl)
    header = Header()
    h_style = Style(name="H1-Header", family="paragraph")
    h_style.addElement(ParagraphProperties(textalign="left", margintop="0pt", marginbottom="3pt"))
    h_style.addElement(TextProperties(fontsize="16pt", fontweight="bold", color=accent))
    doc.styles.addElement(h_style)
    p_title = P(text=header_title, stylename=h_style)
    header.addElement(p_title)
    if header_sub:
        hsub_style = Style(name="H2-Header", family="paragraph")
        hsub_style.addElement(ParagraphProperties(textalign="left", margintop="0pt", marginbottom="0pt"))
        hsub_style.addElement(TextProperties(fontsize="9pt", color="#666666", fontstyle="italic"))
        doc.styles.addElement(hsub_style)
        header.addElement(P(text=header_sub, stylename=hsub_style))
    mp.addElement(header)

    footer = Footer()
    f_style = Style(name="F-Footer", family="paragraph")
    f_style.addElement(ParagraphProperties(textalign="center", margintop="6pt"))
    f_style.addElement(TextProperties(fontsize="8pt", color="#888888"))
    doc.styles.addElement(f_style)
    footer.addElement(P(text=f"{footer_left} · {datetime.now().strftime('%Y-%m-%d')}", stylename=f_style))
    mp.addElement(footer)

    doc.masterstyles.addElement(mp)

    # Default paragraph style for body
    body_style = Style(name="BodyText", family="paragraph")
    body_style.addElement(ParagraphProperties(margintop="6pt", marginbottom="6pt"))
    body_style.addElement(TextProperties(fontsize="11pt", fontname="Liberation Serif"))
    doc.styles.addElement(body_style)

    # Placeholder body paragraph
    placeholder = Style(name="Placeholder", family="paragraph")
    placeholder.addElement(ParagraphProperties(margintop="12pt"))
    placeholder.addElement(TextProperties(fontsize="11pt", color="#999999", fontstyle="italic"))
    doc.styles.addElement(placeholder)
    doc.text.addElement(P(text=body_prompt, stylename=placeholder))

    # Write as template (.ott). mimetype is the only difference from .odt.
    out = TEMPLATES / f"{name}.ott"
    doc.save(str(out))
    # Patch mimetype inside the zip to be a template.
    import zipfile, tempfile, shutil, os
    tmp_dir = tempfile.mkdtemp()
    with zipfile.ZipFile(out, 'r') as zin:
        zin.extractall(tmp_dir)
    mimetype_path = Path(tmp_dir) / "mimetype"
    mimetype_path.write_text("application/vnd.oasis.opendocument.text-template")
    # Re-pack preserving mimetype first and uncompressed (standard ODF convention).
    tmp_zip = out.with_suffix('.ott.tmp')
    with zipfile.ZipFile(tmp_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('mimetype', mimetype_path.read_text(), zipfile.ZIP_STORED)
        for root, dirs, files in os.walk(tmp_dir):
            for f in files:
                fp = Path(root) / f
                rel = fp.relative_to(tmp_dir).as_posix()
                if rel == 'mimetype':
                    continue
                zf.write(fp, rel)
    shutil.rmtree(tmp_dir)
    shutil.move(tmp_zip, out)
    return out


def main() -> None:
    _make_template(
        "business",
        header_title="Business Correspondence",
        header_sub="Professional · Concise · Action-oriented",
        footer_left="Tahuti Business Mail",
        body_prompt="[Compose the professional email body here. The result from Tahuti will replace this paragraph.]",
        accent="#1a3c6c",
    )
    _make_template(
        "personal",
        header_title="Personal Note",
        header_sub="Warm · Friendly · Sincere",
        footer_left="Tahuti Personal Mail",
        body_prompt="[Compose the personal email body here. The result from Tahuti will replace this paragraph.]",
        accent="#6b3a1d",
    )
    print(f"Templates created in {TEMPLATES}")


if __name__ == "__main__":
    main()
