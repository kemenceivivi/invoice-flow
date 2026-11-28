import hashlib
import shutil
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Document
from app.db.repositories import get_document, register_upload
from app.processing import queue
from app.processing.pipeline import PipelineDeps
from app.processing.queue import Worker, recover_on_startup
from tests.fakes import FakeMnb

FIX = Path(__file__).parent / "fixtures" / "pdf"


@dataclass
class WorkerEnv:
    sf: sessionmaker[Session]
    files_dir: Path
    worker: Worker

    def enqueue(self, name: str) -> int:
        data = (FIX / f"{name}.pdf").read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        self.files_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIX / f"{name}.pdf", self.files_dir / f"{sha}.pdf")
        with self.sf.begin() as s:
            doc, _ = register_upload(s, sha, f"{name}.pdf", len(data), "test")
            return doc.id

    def doc(self, doc_id: int) -> Document:
        with self.sf() as s:
            d = get_document(s, doc_id)
            assert d is not None
            return d

    def status(self, doc_id: int) -> str:
        return self.doc(doc_id).status

    def set_status(self, doc_id: int, status: str) -> None:
        with self.sf.begin() as s:
            d = get_document(s, doc_id)
            assert d is not None
            d.status = status


@pytest.fixture
def worker_env(session_factory: sessionmaker[Session], tmp_path: Path) -> Iterator[WorkerEnv]:
    mnb = FakeMnb()
    mnb.quotes("PLN", {date(2026, 3, 13): "89.00", date(2026, 3, 16): "89.20"})
    deps = PipelineDeps(session_factory, tmp_path / "files", None)
    worker = Worker(deps, mnb, concurrency=3, poll_interval_s=60, today=lambda: date(2026, 4, 1))
    yield WorkerEnv(session_factory, tmp_path / "files", worker)
    worker.stop()


def test_run_once_processes_queue_then_fx(worker_env: WorkerEnv) -> None:
    ids = [worker_env.enqueue(n) for n in ("hu_table", "pl_faktura", "proforma")]
    worker_env.worker.run_once()
    assert [worker_env.status(i) for i in ids] == ["completed", "completed", "error"]


def test_recover_on_startup(worker_env: WorkerEnv) -> None:
    p, q = worker_env.enqueue("hu_table"), worker_env.enqueue("pl_faktura")
    worker_env.set_status(p, "processing")
    recover_on_startup(worker_env.sf)
    assert worker_env.doc(p).status == "error" and worker_env.doc(p).retryable
    assert [i["code"] for i in worker_env.doc(p).issues] == ["interrupted"]
    worker_env.worker.run_once()
    assert worker_env.status(q) == "completed"


def test_exception_in_one_document_does_not_stop_loop(
    worker_env: WorkerEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad, good = worker_env.enqueue("hu_table"), worker_env.enqueue("pl_faktura")
    real = queue.process_document

    def flaky(doc_id: int, deps: PipelineDeps) -> None:
        if doc_id == bad:
            raise RuntimeError("boom")
        real(doc_id, deps)

    monkeypatch.setattr(queue, "process_document", flaky)
    worker_env.worker.run_once()
    assert worker_env.status(good) == "completed"
    assert worker_env.status(bad) == "error"
    assert [i["code"] for i in worker_env.doc(bad).issues] == ["internal"]


def test_background_thread_wakes_on_signal(worker_env: WorkerEnv) -> None:
    worker_env.worker.start()
    doc = worker_env.enqueue("hu_table")
    worker_env.worker.wake()
    deadline = time.monotonic() + 5
    while worker_env.status(doc) != "completed" and time.monotonic() < deadline:
        time.sleep(0.05)
    worker_env.worker.stop()
    assert worker_env.status(doc) == "completed"
