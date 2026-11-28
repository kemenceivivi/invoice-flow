"""Draw the fixture PDFs from SPECS: ``python -m tests.fixtures.make_pdfs``.

The output is byte-for-byte deterministic (``invariant=1``), so the PDFs can be committed and
regenerated without spurious diffs. A Unicode TrueType font is needed for ő, ű and ł.
"""

from io import BytesIO
from pathlib import Path

from reportlab.lib import pdfencrypt
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from tests.fixtures.specs import SPECS, FixtureSpec, Item

OUT_DIR = Path(__file__).parent / "pdf"
FONT_NAME = "FixtureSans"
FONT_CANDIDATES = (
    Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    Path("/Library/Fonts/Arial.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
)


def _register_font() -> None:
    for path in FONT_CANDIDATES:
        if path.is_file():
            pdfmetrics.registerFont(TTFont(FONT_NAME, str(path)))
            return
    raise SystemExit("No Unicode TrueType font found; install DejaVu Sans or Arial.")


def _draw(
    name: str, pages: list[list[Item]], encrypt: pdfencrypt.StandardEncryption | None = None
) -> bytes:
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=A4, invariant=1, encrypt=encrypt)
    canvas.setTitle(name)
    canvas.setAuthor("InvoiceFlow test fixtures")
    _, height = A4
    for page in pages:
        for x, y, text, size in page:
            canvas.setFont(FONT_NAME, size)
            canvas.drawString(x, height - y, text)
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def build(spec: FixtureSpec, by_name: dict[str, FixtureSpec]) -> bytes:
    if spec.name == "not_a_pdf":
        return "Ez nem PDF, csak egy szövegfájl .pdf kiterjesztéssel.\n".encode()
    if spec.name == "corrupt":
        whole = _draw("hu_table", by_name["hu_table"].pages)
        return whole[: len(whole) // 2]
    if spec.name == "encrypted":
        encryption = pdfencrypt.StandardEncryption("user-secret", "owner-secret", strength=128)
        return _draw(spec.name, spec.pages, encrypt=encryption)
    if spec.name == "no_text":
        buffer = BytesIO()
        canvas = Canvas(buffer, pagesize=A4, invariant=1)
        canvas.setTitle(spec.name)
        canvas.rect(50, 500, 300, 200, stroke=1, fill=0)
        canvas.showPage()
        canvas.save()
        return buffer.getvalue()
    return _draw(spec.name, spec.pages)


def main() -> None:
    _register_font()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    by_name = {spec.name: spec for spec in SPECS}
    for spec in SPECS:
        (OUT_DIR / f"{spec.name}.pdf").write_bytes(build(spec, by_name))
    print(f"{len(SPECS)} fixtures written to {OUT_DIR}")


if __name__ == "__main__":
    main()
