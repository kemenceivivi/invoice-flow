from pathlib import Path

from app.config import load_settings


def test_defaults_match_architecture() -> None:
    s = load_settings({})
    assert s.database_path == Path("/data/invoiceflow.db")
    assert s.files_dir == Path("/data/files")
    assert s.openrouter_model == "google/gemini-2.5-flash"
    assert s.llm_base_url == "https://openrouter.ai/api/v1"
    assert s.mnb_url == "http://www.mnb.hu/arfolyamok.asmx"
    assert (s.llm_timeout_s, s.mnb_timeout_s, s.worker_concurrency, s.max_upload_mb) == (
        60,
        15,
        3,
        20,
    )
    assert s.llm_enabled is False


def test_llm_enabled_with_key_and_overrides() -> None:
    s = load_settings(
        {"OPENROUTER_API_KEY": "k", "OPENROUTER_MODEL": "x/y", "WORKER_CONCURRENCY": "5"}
    )
    assert s.llm_enabled and s.openrouter_model == "x/y" and s.worker_concurrency == 5


def test_blank_key_disables_llm() -> None:
    assert load_settings({"OPENROUTER_API_KEY": "  "}).llm_enabled is False
