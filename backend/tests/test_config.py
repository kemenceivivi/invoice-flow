from pathlib import Path

import pytest

from app.config import load_settings


def test_defaults_match_architecture() -> None:
    s = load_settings({})
    assert s.database_path == Path("/data/invoiceflow.db")
    assert s.files_dir == Path("/data/files")
    assert s.openrouter_model == "openai/gpt-4.1-mini"
    assert s.llm_base_url == "https://openrouter.ai/api/v1"
    assert s.mnb_url == "http://www.mnb.hu/arfolyamok.asmx"
    assert (s.llm_timeout_s, s.mnb_timeout_s, s.worker_concurrency, s.max_upload_mb) == (
        60,
        15,
        3,
        20,
    )
    assert s.llm_enabled is False
    assert s.llm_max_calls_per_day == 200


def test_llm_enabled_with_key_and_overrides() -> None:
    s = load_settings(
        {"OPENROUTER_API_KEY": "k", "OPENROUTER_MODEL": "x/y", "WORKER_CONCURRENCY": "5"}
    )
    assert s.llm_enabled and s.openrouter_model == "x/y" and s.worker_concurrency == 5


def test_env_example_names_the_default_model_and_limit() -> None:
    lines = (Path(__file__).parents[2] / ".env.example").read_text(encoding="utf-8").splitlines()
    example = dict(line.split("=", 1) for line in lines if "=" in line and line[0] != "#")
    s = load_settings({})
    assert example["OPENROUTER_MODEL"] == s.openrouter_model
    assert example["LLM_MAX_CALLS_PER_DAY"] == str(s.llm_max_calls_per_day)
    assert example["OPENROUTER_API_KEY"] == ""


@pytest.mark.parametrize("raw", ["-1", "sok"])
def test_invalid_call_limit_is_rejected_at_startup(raw: str) -> None:
    with pytest.raises(ValueError):
        load_settings({"LLM_MAX_CALLS_PER_DAY": raw})


def test_blank_key_disables_llm() -> None:
    assert load_settings({"OPENROUTER_API_KEY": "  "}).llm_enabled is False
