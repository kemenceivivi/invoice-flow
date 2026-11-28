import sqlite3
from contextlib import closing
from typing import Literal

from fastapi import FastAPI, Response, status
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.config import Settings, load_settings


class HealthResponse(BaseModel):
    status: Literal["ok", "error"]
    database: Literal["ok", "error"]


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(title="InvoiceFlow")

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
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="frontend")

    return app


app = create_app(load_settings())
