import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.extraction.llm import (
    SCHEMA_VERSION,
    LlmClient,
    daily_limit,
    make_llm_extractor,
    parse_llm_response,
    render_pdf_for_llm,
)
from app.extraction.validate import validate
from app.processing.pipeline import LlmInvalidResponse, LlmLimitReached, LlmUnavailable
from tests.pdf_builder import make_pdf

PDF = make_pdf([[(50, 100, "Számlaszám: A-1"), (50, 115, "Fizetendő: 1 270 Ft")]])
FIX = Path(__file__).parent / "fixtures" / "llm"


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIX / name).read_text(encoding="utf-8"))
    return data


def chat(content: dict[str, Any] | str) -> httpx.Response:
    text = content if isinstance(content, str) else json.dumps(content)
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def client(handler: Any) -> LlmClient:
    return LlmClient("https://x/api/v1", "k", "m", 5, httpx.MockTransport(handler))


def test_good_response_becomes_llm_extraction() -> None:
    e = parse_llm_response(load("good.json"), PDF)
    assert e.method == "llm" and e.fields["gross_amount"].value == Decimal("1270")
    assert "value_not_in_source" not in {i.code for i in validate(e, PDF)}


def test_invented_amount_is_flagged() -> None:
    e = parse_llm_response(load("invented_amount.json"), PDF)
    assert ("value_not_in_source", "gross_amount") in {(i.code, i.field) for i in validate(e, PDF)}


def test_unknown_line_id_is_flagged() -> None:
    e = parse_llm_response(load("wrong_line.json"), PDF)
    assert ("value_not_in_source", "gross_amount") in {(i.code, i.field) for i in validate(e, PDF)}


def test_schema_violation_raises_invalid() -> None:
    with pytest.raises(LlmInvalidResponse):
        parse_llm_response({"gross_amount": 5}, PDF)
    with pytest.raises(LlmInvalidResponse):
        client(lambda _: httpx.Response(200, json=load("not_json.json"))).complete_json(
            "s", "u", {}
        )


def test_cache_prevents_second_call(session_factory: sessionmaker[Session]) -> None:
    calls = 0

    def h(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return chat(load("good.json"))

    ex = make_llm_extractor(client(h), session_factory)
    ex(PDF, "a" * 64)
    ex(PDF, "a" * 64)
    assert calls == 1


def test_failed_validation_is_still_cached(session_factory: sessionmaker[Session]) -> None:
    calls = 0

    def h(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return chat(load("invented_amount.json"))

    ex = make_llm_extractor(client(h), session_factory)
    ex(PDF, "b" * 64)
    ex(PDF, "b" * 64)
    assert calls == 1


def test_rate_limit_retried_once_then_unavailable() -> None:
    calls = 0

    def h(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, json={"error": "slow down"})

    with pytest.raises(LlmUnavailable):
        client(h).complete_json("s", "u", {})
    assert calls == 2


def test_every_request_counts_against_the_daily_limit(
    session_factory: sessionmaker[Session],
) -> None:
    calls = 0

    def h(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503)

    limited = client(h)
    limited.before_request = daily_limit(session_factory, 3)
    with pytest.raises(LlmUnavailable):
        limited.complete_json("s", "u", {})  # first try and its retry
    with pytest.raises(LlmLimitReached):
        limited.complete_json("s", "u", {})  # the third request, then the limit
    with pytest.raises(LlmLimitReached):
        limited.complete_json("s", "u", {})
    assert calls == 3


def test_limit_survives_a_restart_and_resets_the_next_day(
    session_factory: sessionmaker[Session],
) -> None:
    day = "2026-11-29"
    daily_limit(session_factory, 1, lambda: day)()
    after_restart = daily_limit(session_factory, 1, lambda: day)
    with pytest.raises(LlmLimitReached):
        after_restart()
    daily_limit(session_factory, 1, lambda: "2026-11-30")()


def test_zero_limit_allows_no_request(session_factory: sessionmaker[Session]) -> None:
    with pytest.raises(LlmLimitReached):
        daily_limit(session_factory, 0)()


def test_parallel_requests_cannot_exceed_the_limit(
    session_factory: sessionmaker[Session],
) -> None:
    acquire = daily_limit(session_factory, 5)

    def attempt(_: int) -> bool:
        try:
            acquire()
        except LlmLimitReached:
            return False
        return True

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(attempt, range(40))) == 5


def test_cached_answer_does_not_count(session_factory: sessionmaker[Session]) -> None:
    limited = client(lambda _: chat(load("good.json")))
    limited.before_request = daily_limit(session_factory, 1)
    extract = make_llm_extractor(limited, session_factory)
    extract(PDF, "a" * 64)
    extract(PDF, "a" * 64)
    with pytest.raises(LlmLimitReached):
        extract(PDF, "b" * 64)


def test_request_uses_configured_model_and_json_schema() -> None:
    seen: list[httpx.Request] = []

    def h(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return chat(load("good.json"))

    ex_client = client(h)
    ex_client.complete_json("system", "user", {"type": "object"})
    body = json.loads(seen[0].content)
    assert str(seen[0].url) == "https://x/api/v1/chat/completions"
    assert seen[0].headers["Authorization"] == "Bearer k"
    assert body["model"] == "m" and body["temperature"] == 0
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["schema"] == {"type": "object"}


def test_render_marks_pages_and_line_ids() -> None:
    text = render_pdf_for_llm(PDF)
    assert "[p1:l2] Fizetendő: 1 270 Ft" in text and "1. oldal" in text
    assert SCHEMA_VERSION == "1"


def test_app_wires_llm_only_with_a_key(tmp_path: Path) -> None:
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from app.config import load_settings
    from app.main import create_app
    from tests.fakes import FakeMnb

    base = replace(load_settings({}), database_path=tmp_path / "db", files_dir=tmp_path / "f")
    for key, enabled in (("", False), ("test-key", True)):
        app = create_app(replace(base, openrouter_api_key=key), mnb=FakeMnb(), start_worker=False)
        with TestClient(app):
            assert (app.state.worker.deps.llm is not None) is enabled


def test_app_applies_the_configured_daily_limit(tmp_path: Path) -> None:
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from app.config import load_settings
    from app.main import create_app
    from tests.fakes import FakeMnb

    settings = replace(
        load_settings({"LLM_MAX_CALLS_PER_DAY": "0"}),
        database_path=tmp_path / "db",
        files_dir=tmp_path / "f",
        openrouter_api_key="test-key",
        llm_base_url="http://127.0.0.1:9",  # never reached: the limit comes first
    )
    app = create_app(settings, mnb=FakeMnb(), start_worker=False)
    with TestClient(app), pytest.raises(LlmLimitReached):
        app.state.worker.deps.llm(PDF, "a" * 64)
