"""Uploaded PDFs on disk: staged with a running hash, then moved to <sha256>.pdf."""

import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Literal

CHUNK = 1024 * 1024
PDF_MAGIC = b"%PDF-"

RejectCode = Literal["not_pdf", "too_large"]


@dataclass(frozen=True)
class StagedFile:
    sha256: str
    tmp_path: Path
    size: int


class UploadRejected(Exception):
    def __init__(self, code: RejectCode) -> None:
        super().__init__(code)
        self.code: RejectCode = code


def stage_upload(src: BinaryIO, tmp_dir: Path, max_bytes: int) -> StagedFile:
    """Copy src to a temporary file in chunks, hashing it; reject non-PDF or oversized."""
    tmp_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    head = b""
    fd, name = tempfile.mkstemp(dir=tmp_dir, suffix=".part")
    path = Path(name)
    try:
        with os.fdopen(fd, "wb") as out:
            while chunk := src.read(CHUNK):
                if len(head) < len(PDF_MAGIC):
                    head += chunk[: len(PDF_MAGIC) - len(head)]
                    if len(head) >= len(PDF_MAGIC) and head != PDF_MAGIC:
                        raise UploadRejected("not_pdf")
                size += len(chunk)
                if size > max_bytes:
                    raise UploadRejected("too_large")
                digest.update(chunk)
                out.write(chunk)
        if head != PDF_MAGIC:
            raise UploadRejected("not_pdf")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return StagedFile(digest.hexdigest(), path, size)


def pdf_path(files_dir: Path, sha256: str) -> Path:
    return files_dir / f"{sha256}.pdf"


def commit_file(staged: StagedFile, files_dir: Path) -> Path:
    files_dir.mkdir(parents=True, exist_ok=True)
    target = pdf_path(files_dir, staged.sha256)
    os.replace(staged.tmp_path, target)
    return target


def remove_file(files_dir: Path, sha256: str) -> None:
    pdf_path(files_dir, sha256).unlink(missing_ok=True)
