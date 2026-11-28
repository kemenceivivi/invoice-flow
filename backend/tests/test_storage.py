import hashlib
from io import BytesIO
from pathlib import Path

import pytest

from app.storage import UploadRejected, commit_file, pdf_path, remove_file, stage_upload

PDF = b"%PDF-1.4\n" + b"x" * 5000


def test_stage_hashes_and_measures(tmp_path: Path) -> None:
    staged = stage_upload(BytesIO(PDF), tmp_path / "tmp", max_bytes=10_000)
    assert staged.sha256 == hashlib.sha256(PDF).hexdigest() and staged.size == len(PDF)
    assert staged.tmp_path.read_bytes() == PDF


def test_text_is_not_pdf(tmp_path: Path) -> None:
    with pytest.raises(UploadRejected) as exc:
        stage_upload(BytesIO(b"hello world"), tmp_path / "tmp", max_bytes=10_000)
    assert exc.value.code == "not_pdf"
    assert list((tmp_path / "tmp").iterdir()) == []


def test_too_large(tmp_path: Path) -> None:
    with pytest.raises(UploadRejected) as exc:
        stage_upload(BytesIO(PDF), tmp_path / "tmp", max_bytes=100)
    assert exc.value.code == "too_large"
    assert list((tmp_path / "tmp").iterdir()) == []


def test_commit_moves_file(tmp_path: Path) -> None:
    staged = stage_upload(BytesIO(PDF), tmp_path / "tmp", max_bytes=10_000)
    target = commit_file(staged, tmp_path / "files")
    assert target == pdf_path(tmp_path / "files", staged.sha256) and target.exists()
    assert not staged.tmp_path.exists()
    remove_file(tmp_path / "files", staged.sha256)
    assert not target.exists()
