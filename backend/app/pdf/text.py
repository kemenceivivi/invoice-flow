"""PDF text as pages of lines and column segments, with stable line ids."""

import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import pdfplumber
from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect

LINE_TOLERANCE = 3.0  # words whose tops differ by at most this many points share a line
SEGMENT_GAP_FACTOR = 1.5  # a gap wider than this many font sizes starts a new segment
MIN_TEXT_CHARS = 20

PdfReadErrorCode = Literal["corrupt_pdf", "encrypted", "no_text"]


@dataclass(frozen=True)
class Segment:
    text: str
    x0: float
    x1: float


@dataclass(frozen=True)
class Line:
    id: str
    page: int
    top: float
    bottom: float
    x0: float
    x1: float
    segments: tuple[Segment, ...]

    @property
    def text(self) -> str:
        return " ".join(s.text for s in self.segments)


@dataclass(frozen=True)
class Page:
    number: int
    width: float
    height: float
    lines: tuple[Line, ...]


@dataclass(frozen=True)
class PdfText:
    pages: tuple[Page, ...]

    def lines(self) -> Iterator[Line]:
        for page in self.pages:
            yield from page.lines

    def line(self, line_id: str) -> Line | None:
        return next((line for line in self.lines() if line.id == line_id), None)

    def full_text(self) -> str:
        return "\n".join(line.text for line in self.lines())


class PdfReadError(Exception):
    def __init__(self, code: PdfReadErrorCode, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code: PdfReadErrorCode = code


def _is_password_error(exc: BaseException) -> bool:
    seen: set[int] = set()
    stack: list[BaseException] = [exc]
    while stack:
        current = stack.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, PDFPasswordIncorrect | PDFEncryptionError):
            return True
        stack.extend(a for a in current.args if isinstance(a, BaseException))
        for linked in (current.__cause__, current.__context__):
            if linked is not None:
                stack.append(linked)
    return False


def _segments(words: list[dict[str, Any]]) -> tuple[Segment, ...]:
    segments: list[Segment] = []
    current: list[dict[str, Any]] = []
    for word in words:
        if current:
            prev = current[-1]
            size = max(float(prev.get("size", 10)), float(word.get("size", 10)))
            if float(word["x0"]) - float(prev["x1"]) > SEGMENT_GAP_FACTOR * size:
                segments.append(_segment(current))
                current = []
        current.append(word)
    if current:
        segments.append(_segment(current))
    return tuple(segments)


def _segment(words: list[dict[str, Any]]) -> Segment:
    return Segment(
        text=" ".join(str(w["text"]) for w in words),
        x0=float(words[0]["x0"]),
        x1=float(words[-1]["x1"]),
    )


def _left_to_right(row: list[tuple[int, dict[str, Any]]]) -> list[dict[str, Any]]:
    """Order a row's words by x, keeping runs drawn left to right together.

    Text drawn over other text (a value printed across its label) would interleave
    character-wise if sorted word by word; runs in content-stream order stay intact.
    """
    runs: list[list[dict[str, Any]]] = []
    for _, word in sorted(row, key=lambda item: item[0]):
        if runs and float(word["x0"]) >= float(runs[-1][-1]["x0"]):
            runs[-1].append(word)
        else:
            runs.append([word])
    runs.sort(key=lambda run: float(run[0]["x0"]))
    return [word for run in runs for word in run]


def lines_from_words(page_number: int, words: list[dict[str, Any]]) -> tuple[Line, ...]:
    """Group words (pdfplumber dicts with x0, x1, top, bottom, text, size) into lines.

    ``words`` are in content-stream order (``use_text_flow=True``).
    """
    rows: list[list[tuple[int, dict[str, Any]]]] = []
    ordered = sorted(enumerate(words), key=lambda item: (float(item[1]["top"]), item[0]))
    for index, word in ordered:
        if rows and abs(float(word["top"]) - float(rows[-1][0][1]["top"])) <= LINE_TOLERANCE:
            rows[-1].append((index, word))
        else:
            rows.append([(index, word)])
    lines: list[Line] = []
    for index, indexed_row in enumerate(rows, start=1):
        row = _left_to_right(indexed_row)
        lines.append(
            Line(
                id=f"p{page_number}:l{index}",
                page=page_number,
                top=min(float(w["top"]) for w in row),
                bottom=max(float(w["bottom"]) for w in row),
                x0=float(row[0]["x0"]),
                x1=max(float(w["x1"]) for w in row),
                segments=_segments(row),
            )
        )
    return tuple(lines)


def _check_structure(path: Path) -> None:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise PdfReadError("corrupt_pdf", str(exc)) from exc
    if not data.lstrip()[:5] == b"%PDF-" or b"%%EOF" not in data[-1024:]:
        raise PdfReadError("corrupt_pdf", "missing PDF header or end-of-file marker")


def read_pdf(path: Path) -> PdfText:
    """Read all pages; raise PdfReadError for corrupt, encrypted or text-less files."""
    _check_structure(path)
    pages: list[Page] = []
    try:
        with pdfplumber.open(path) as pdf:
            for number, page in enumerate(pdf.pages, start=1):
                words = page.extract_words(extra_attrs=["size"], use_text_flow=True)
                pages.append(
                    Page(
                        number=number,
                        width=float(page.width),
                        height=float(page.height),
                        lines=lines_from_words(number, words),
                    )
                )
    except PdfReadError:
        raise
    except Exception as exc:  # pdfminer raises many unrelated exception types
        if _is_password_error(exc):
            raise PdfReadError("encrypted") from exc
        raise PdfReadError("corrupt_pdf", repr(exc)) from exc
    result = PdfText(tuple(pages))
    if len("".join(result.full_text().split())) < MIN_TEXT_CHARS:
        raise PdfReadError("no_text")
    return result


def _main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Használat: python -m app.pdf.text <fájl.pdf>", file=sys.stderr)
        return 2
    try:
        pdf = read_pdf(Path(argv[0]))
    except PdfReadError as exc:
        print(f"Hiba: {exc.code}", file=sys.stderr)
        return 1
    for line in pdf.lines():
        cells = " | ".join(s.text for s in line.segments)
        print(f"{line.id:<9} x0={line.x0:6.1f}  {cells}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
