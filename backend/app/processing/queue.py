"""Background worker: documents in a bounded pool, then the FX stage on the worker thread."""

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from app.db.repositories import claim_queued, get_document, issue_json, mark_interrupted
from app.fx.mnb_client import MnbApi
from app.processing.fx_stage import run_fx_stage
from app.processing.pipeline import PipelineDeps, process_document

log = logging.getLogger(__name__)


def recover_on_startup(session_factory: sessionmaker[Session]) -> None:
    """Documents interrupted by a restart become retryable errors; queued ones go on."""
    with session_factory.begin() as s:
        count = mark_interrupted(s)
    if count:
        log.warning("startup: %d interrupted document(s) marked as error", count)


class Worker:
    def __init__(
        self,
        deps: PipelineDeps,
        mnb: MnbApi,
        concurrency: int,
        poll_interval_s: float = 5.0,
        today: Callable[[], date] = date.today,
    ) -> None:
        self.deps = deps
        self.mnb = mnb
        self.concurrency = max(1, concurrency)
        self.poll_interval_s = poll_interval_s
        self.today = today
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._run_lock = threading.Lock()

    # --- one pass ---------------------------------------------------------------------------

    def run_once(self) -> None:
        """Process every queued document, then run one FX stage. Synchronous."""
        with self._run_lock:
            with ThreadPoolExecutor(self.concurrency, thread_name_prefix="doc") as pool:
                while not self._stop.is_set():
                    with self.deps.session_factory.begin() as s:
                        ids = claim_queued(s, self.concurrency)
                    if not ids:
                        break
                    list(pool.map(self._process_safely, ids))
            try:
                run_fx_stage(self.deps.session_factory, self.mnb, self.today())
            except Exception:
                log.exception("FX stage failed")

    def _process_safely(self, doc_id: int) -> None:
        try:
            process_document(doc_id, self.deps)
        except Exception:
            log.exception("document %s: processing crashed", doc_id)
            try:
                with self.deps.session_factory.begin() as s:
                    doc = get_document(s, doc_id)
                    if doc is not None:
                        doc.status, doc.retryable = "error", True
                        doc.issues = [issue_json("internal")]
            except Exception:
                log.exception("document %s: could not record the failure", doc_id)

    # --- background thread ------------------------------------------------------------------

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._wake.set()  # pick up queued and waiting work right away
        self._thread = threading.Thread(target=self._loop, name="worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=30)
            self._thread = None

    def wake(self) -> None:
        self._wake.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.wait(self.poll_interval_s)
            self._wake.clear()
            if self._stop.is_set():
                break
            try:
                self.run_once()
            except Exception:
                log.exception("worker loop iteration failed")
