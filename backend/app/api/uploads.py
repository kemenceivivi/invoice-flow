"""POST /uploads: every file is staged, registered and stored on its own."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_session_factory, get_settings, get_worker
from app.api.errors import ApiError
from app.api.schemas import ErrorBody, UploadFileResult, UploadResponse
from app.config import Settings
from app.db.repositories import register_upload
from app.extraction.schema import ISSUE_CODES
from app.processing.queue import Worker
from app.storage import UploadRejected, commit_file, stage_upload

router = APIRouter()


def _store_one(
    upload: UploadFile, sf: sessionmaker[Session], settings: Settings, batch_id: str
) -> UploadFileResult:
    filename = upload.filename or "névtelen.pdf"
    try:
        staged = stage_upload(
            upload.file, settings.files_dir / ".tmp", settings.max_upload_mb * 1024 * 1024
        )
    except UploadRejected as exc:
        return UploadFileResult(
            filename=filename,
            document_id=None,
            outcome="rejected",
            status=None,
            error=ErrorBody(code=exc.code, message=ISSUE_CODES[exc.code][1]),
        )
    try:
        with sf.begin() as s:
            doc, outcome = register_upload(s, staged.sha256, filename, staged.size, batch_id)
            if outcome == "already_uploaded":
                staged.tmp_path.unlink(missing_ok=True)
            else:
                commit_file(staged, settings.files_dir)
            return UploadFileResult(
                filename=filename, document_id=doc.id, outcome=outcome, status=doc.status
            )
    finally:
        staged.tmp_path.unlink(missing_ok=True)


@router.post("/uploads", status_code=status.HTTP_202_ACCEPTED)
def upload_files(
    sf: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    settings: Annotated[Settings, Depends(get_settings)],
    worker: Annotated[Worker, Depends(get_worker)],
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> UploadResponse:
    if not files:
        raise ApiError(400, "no_files", "Nincs feltöltött fájl.")
    batch_id = uuid.uuid4().hex
    results = [_store_one(f, sf, settings, batch_id) for f in files]
    worker.wake()
    return UploadResponse(batch_id=batch_id, files=results)


@router.post("/fx/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_fx(worker: Annotated[Worker, Depends(get_worker)]) -> dict[str, str]:
    """Run the FX stage now (it runs after the queue on the worker thread)."""
    worker.wake()
    return {"status": "scheduled"}
