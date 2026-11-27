import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Response, status
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

DATABASE_PATH = Path(os.getenv("DATABASE_PATH", "data/invoiceflow.db"))
STATIC_DIR = Path(os.getenv("STATIC_DIR", "static"))

app = FastAPI(title="InvoiceFlow")


class HealthResponse(BaseModel):
    status: Literal["ok", "error"]
    database: Literal["ok", "error"]


@app.get("/api/health")
def health(response: Response) -> HealthResponse:
    try:
        DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(DATABASE_PATH)) as connection:
            connection.execute("SELECT 1")
    except (sqlite3.Error, OSError):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(status="error", database="error")
    return HealthResponse(status="ok", database="ok")


# The built frontend is only present in the Docker image; in local development Vite serves it.
# Mounted last so that it never shadows the /api routes.
if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="frontend")
