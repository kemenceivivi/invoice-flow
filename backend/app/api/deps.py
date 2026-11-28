"""Shared request dependencies: settings, session factory and worker from app.state."""

from fastapi import Request
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.processing.queue import Worker


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_session_factory(request: Request) -> sessionmaker[Session]:
    factory: sessionmaker[Session] = request.app.state.session_factory
    return factory


def get_worker(request: Request) -> Worker:
    worker: Worker = request.app.state.worker
    return worker
