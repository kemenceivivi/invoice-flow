import logging
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing
from typing import Any, Literal

from fastapi import FastAPI, Response, status
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.api import documents, report, uploads
from app.api import settings as settings_api
from app.api.errors import install_error_handlers
from app.config import Settings, load_settings
from app.db.session import init_db, make_engine, make_session_factory
from app.extraction.llm import LlmClient, daily_limit, make_llm_extractor
from app.fx.mnb_client import MnbApi, MnbClient
from app.processing.pipeline import LlmExtractor, PipelineDeps
from app.processing.queue import Worker, recover_on_startup


class HealthResponse(BaseModel):
    status: Literal["ok", "error"]
    database: Literal["ok", "error"]


class RevalidatedStaticFiles(StaticFiles):
    """Without Cache-Control, browsers may show the cached UI without asking the server."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def _configure_logging() -> None:
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
        )


def create_app(
    settings: Settings,
    *,
    mnb: MnbApi | None = None,
    llm: LlmExtractor | None = None,
    start_worker: bool = True,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        _configure_logging()
        engine = make_engine(settings.database_path)
        init_db(engine)
        session_factory = make_session_factory(engine)
        settings.files_dir.mkdir(parents=True, exist_ok=True)
        extractor = llm
        if extractor is None and settings.llm_enabled:
            extractor = make_llm_extractor(
                LlmClient(
                    settings.llm_base_url,
                    settings.openrouter_api_key,
                    settings.openrouter_model,
                    settings.llm_timeout_s,
                    before_request=daily_limit(session_factory, settings.llm_max_calls_per_day),
                ),
                session_factory,
            )
        deps = PipelineDeps(session_factory, settings.files_dir, extractor)
        client = mnb or MnbClient(settings.mnb_url, settings.mnb_timeout_s)
        worker = Worker(deps, client, settings.worker_concurrency)
        app.state.settings = settings
        app.state.session_factory = session_factory
        app.state.worker = worker
        recover_on_startup(session_factory)
        if start_worker:
            worker.start()
        try:
            yield
        finally:
            worker.stop()
            engine.dispose()

    app = FastAPI(title="InvoiceFlow", lifespan=lifespan)
    install_error_handlers(app)
    for router in (settings_api.router, uploads.router, documents.router, report.router):
        app.include_router(router, prefix="/api")

    @app.get("/api/health")
    def health(response: Response) -> HealthResponse:
        try:
            settings.database_path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(settings.database_path)) as connection:
                connection.execute("SELECT 1")
        except (sqlite3.Error, OSError):
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return HealthResponse(status="error", database="error")
        return HealthResponse(status="ok", database="ok")

    # The built frontend is only present in the Docker image; in local development Vite
    # serves it. Mounted last so that it never shadows the /api routes.
    if settings.static_dir.is_dir():
        frontend = RevalidatedStaticFiles(directory=settings.static_dir, html=True)
        app.mount("/", frontend, name="frontend")

    return app


app = create_app(load_settings())
