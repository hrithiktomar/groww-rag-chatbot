"""Phase 5 tests for the Groq client and prompt."""

from __future__ import annotations

import pytest

from backend import config, llm_client


def test_build_messages_contains_rules_context_and_question() -> None:
    messages = llm_client.build_messages("What is the exit load?", "[Source 1]\nText: 1%")
    assert messages[0]["role"] == "system"
    assert "NOT_FOUND" in messages[0]["content"]
    assert "three sentences" in messages[0]["content"]
    assert "<context>" in messages[1]["content"]
    assert "What is the exit load?" in messages[1]["content"]


def test_empty_context_returns_not_found(monkeypatch) -> None:
    monkeypatch.setattr(llm_client, "_completion", lambda messages: "should not run")
    assert llm_client.generate_answer("question", "") == "NOT_FOUND"


def test_generate_answer_passes_through(monkeypatch) -> None:
    monkeypatch.setattr(llm_client, "_completion", lambda messages: "The exit load is 1%.")
    assert llm_client.generate_answer("q", "ctx") == "The exit load is 1%."


def test_generate_answer_strips_code_fences(monkeypatch) -> None:
    monkeypatch.setattr(
        llm_client, "_completion", lambda messages: "```text\nThe exit load is 1%.\n```"
    )
    assert llm_client.generate_answer("q", "ctx") == "The exit load is 1%."


def test_not_found_token_is_preserved(monkeypatch) -> None:
    monkeypatch.setattr(llm_client, "_completion", lambda messages: "NOT_FOUND")
    assert llm_client.generate_answer("q", "ctx") == "NOT_FOUND"


def test_retries_once_on_timeout(monkeypatch) -> None:
    calls = {"n": 0}

    def flaky(messages):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("timed out")
        return "The exit load is 1%."

    monkeypatch.setattr(llm_client, "_completion", flaky)
    monkeypatch.setattr(llm_client.time, "sleep", lambda *_: None)

    assert llm_client.generate_answer("q", "ctx") == "The exit load is 1%."
    assert calls["n"] == 2


def test_no_retry_on_auth_error(monkeypatch) -> None:
    class AuthError(Exception):
        status_code = 401

    calls = {"n": 0}

    def unauthorized(messages):
        calls["n"] += 1
        raise AuthError("unauthorized")

    monkeypatch.setattr(llm_client, "_completion", unauthorized)

    with pytest.raises(llm_client.LLMError):
        llm_client.generate_answer("q", "ctx")
    assert calls["n"] == 1


def test_missing_key_raises(monkeypatch) -> None:
    monkeypatch.setattr(llm_client.config, "GROQ_API_KEY", "")
    with pytest.raises(llm_client.LLMError):
        llm_client.generate_answer("q", "ctx")


def test_is_configured() -> None:
    assert llm_client.is_configured() is True
