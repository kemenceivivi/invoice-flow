import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_path: Path
    files_dir: Path
    static_dir: Path
    openrouter_api_key: str
    openrouter_model: str
    llm_base_url: str
    llm_timeout_s: float
    llm_max_calls_per_day: int
    mnb_url: str
    mnb_timeout_s: float
    worker_concurrency: int
    max_upload_mb: int

    @property
    def llm_enabled(self) -> bool:
        return bool(self.openrouter_api_key.strip())


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    def get(name: str, default: str) -> str:
        value = env.get(name, "").strip()
        return value or default

    max_calls = int(get("LLM_MAX_CALLS_PER_DAY", "200"))
    if max_calls < 0:
        raise ValueError("LLM_MAX_CALLS_PER_DAY must not be negative")

    return Settings(
        database_path=Path(get("DATABASE_PATH", "/data/invoiceflow.db")),
        files_dir=Path(get("FILES_DIR", "/data/files")),
        static_dir=Path(get("STATIC_DIR", "/app/static")),
        openrouter_api_key=env.get("OPENROUTER_API_KEY", ""),
        openrouter_model=get("OPENROUTER_MODEL", "openai/gpt-4.1-mini"),
        llm_base_url=get("LLM_BASE_URL", "https://openrouter.ai/api/v1"),
        llm_timeout_s=float(get("LLM_TIMEOUT_S", "60")),
        llm_max_calls_per_day=max_calls,
        mnb_url=get("MNB_URL", "http://www.mnb.hu/arfolyamok.asmx"),
        mnb_timeout_s=float(get("MNB_TIMEOUT_S", "15")),
        worker_concurrency=int(get("WORKER_CONCURRENCY", "3")),
        max_upload_mb=int(get("MAX_UPLOAD_MB", "20")),
    )
