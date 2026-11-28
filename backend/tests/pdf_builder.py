"""Build a PdfText from hand-placed text, without a PDF."""

from app.pdf.text import Line, Page, PdfText, Segment

PAGE_WIDTH, PAGE_HEIGHT = 595.0, 842.0
FONT_SIZE = 10.0
CHAR_WIDTH = 0.5 * FONT_SIZE


def make_pdf(pages: list[list[tuple[float, float, str]]]) -> PdfText:
    """Each inner list is one page of (x0, top, text) items; equal tops share a line."""
    built: list[Page] = []
    for number, items in enumerate(pages, start=1):
        rows: dict[float, list[tuple[float, str]]] = {}
        for x0, top, text in items:
            rows.setdefault(top, []).append((x0, text))
        lines: list[Line] = []
        for index, top in enumerate(sorted(rows), start=1):
            cells = sorted(rows[top])
            segments = tuple(Segment(t, x, x + CHAR_WIDTH * len(t)) for x, t in cells)
            lines.append(
                Line(
                    id=f"p{number}:l{index}",
                    page=number,
                    top=top,
                    bottom=top + FONT_SIZE,
                    x0=segments[0].x0,
                    x1=max(s.x1 for s in segments),
                    segments=segments,
                )
            )
        built.append(Page(number, PAGE_WIDTH, PAGE_HEIGHT, tuple(lines)))
    return PdfText(tuple(built))
