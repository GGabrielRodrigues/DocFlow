from __future__ import annotations

import asyncio
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import BaseModel, Field

from docflow.core.config import Settings
from docflow.domain.document_generation import DocumentGenerationOutput
from docflow.domain.llm import (
    LLMProviderResponseError,
    LLMProviderUnavailableError,
)
from docflow.infra import llm
from docflow.infra.llm import (
    FakeLLMProvider,
    GeminiLLMProvider,
    _gemini_response_schema,
    create_llm_provider,
)


class Summary(BaseModel):
    content: str = Field(min_length=1)


@dataclass
class FakeResponse:
    parsed: Any
    text: str | None
    usage_metadata: SimpleNamespace | None


class FakeAsyncModels:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.responses = responses
        self.calls: list[dict[str, Any]] = []

    async def generate_content(self, **kwargs: Any) -> FakeResponse:
        self.calls.append(kwargs)
        response = self.responses.pop(0)
        if response.text == "timeout":
            await asyncio.Event().wait()
        return response


class FakeAsyncClient:
    def __init__(self, models: FakeAsyncModels) -> None:
        self.models = models

    async def __aenter__(self) -> FakeAsyncClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


class FakeSyncClient:
    def __init__(self, models: FakeAsyncModels) -> None:
        self.models = models
        self.aio = FakeAsyncClient(models)
        self.closed = False

    def close(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_fake_provider_returns_a_typed_response() -> None:
    provider = FakeLLMProvider(
        responses=[Summary(content="resumo")],
        input_tokens=12,
        output_tokens=3,
    )

    result = await provider.generate_structured(
        system_prompt="system",
        user_content="meeting notes",
        response_model=Summary,
    )

    assert result.value == Summary(content="resumo")
    assert (result.provider, result.model, result.input_tokens, result.output_tokens) == (
        "fake",
        "fake",
        12,
        3,
    )
    assert provider.calls[0][2] is Summary


@pytest.mark.asyncio
async def test_gemini_repairs_invalid_output_and_accumulates_token_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    models = FakeAsyncModels(
        [
            FakeResponse(
                parsed=None,
                text='{"unexpected":"field"}',
                usage_metadata=SimpleNamespace(prompt_token_count=4, candidates_token_count=2),
            ),
            FakeResponse(
                parsed=Summary(content="resumo válido"),
                text='{"content":"resumo válido"}',
                usage_metadata=SimpleNamespace(prompt_token_count=8, candidates_token_count=3),
            ),
        ]
    )
    client = FakeSyncClient(models)
    monkeypatch.setattr(llm.genai, "Client", lambda **kwargs: client)
    provider = GeminiLLMProvider("test-key", max_retries=1)

    result = await provider.generate_structured(
        system_prompt="system",
        user_content="meeting notes",
        response_model=Summary,
    )

    assert result.value.content == "resumo válido"
    assert result.input_tokens == 12
    assert result.output_tokens == 5
    assert result.attempts == 2
    assert len(models.calls) == 2
    assert "previous_output" in models.calls[1]["contents"]
    config = models.calls[0]["config"]
    assert config.response_json_schema == _gemini_response_schema(Summary)
    assert config.response_schema is None
    assert config.response_mime_type == "application/json"
    assert client.closed


def test_gemini_schema_keeps_dynamic_field_definitions() -> None:
    schema = _gemini_response_schema(DocumentGenerationOutput)
    fields_schema = schema["properties"]["fields"]

    # Sem additionalProperties o modelo não sabe a forma de cada campo e devolve {}.
    assert fields_schema["type"] == "object"
    assert fields_schema["additionalProperties"] == {"$ref": "#/$defs/GeneratedFieldValue"}
    assert "GeneratedFieldValue" in schema["$defs"]


@pytest.mark.asyncio
async def test_gemini_rejects_invalid_output_after_configured_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    models = FakeAsyncModels(
        [
            FakeResponse(
                parsed=None,
                text='{"invalid":true}',
                usage_metadata=SimpleNamespace(prompt_token_count=1, candidates_token_count=1),
            )
        ]
    )
    monkeypatch.setattr(llm.genai, "Client", lambda **kwargs: FakeSyncClient(models))

    with pytest.raises(LLMProviderResponseError, match="após as retentativas"):
        await GeminiLLMProvider("test-key", max_retries=0).generate_structured(
            system_prompt="system",
            user_content="notes",
            response_model=Summary,
        )


@pytest.mark.asyncio
async def test_gemini_timeout_is_reported_and_client_is_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    models = FakeAsyncModels(
        [
            FakeResponse(
                parsed=None,
                text="timeout",
                usage_metadata=SimpleNamespace(prompt_token_count=0, candidates_token_count=0),
            )
        ]
    )
    client = FakeSyncClient(models)
    monkeypatch.setattr(llm.genai, "Client", lambda **kwargs: client)

    with pytest.raises(LLMProviderUnavailableError, match="tempo limite"):
        await GeminiLLMProvider(
            "test-key",
            timeout_seconds=0.01,
        ).generate_structured(
            system_prompt="system",
            user_content="notes",
            response_model=Summary,
        )
    assert client.closed


@pytest.mark.asyncio
async def test_gemini_requires_token_usage_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    models = FakeAsyncModels([FakeResponse(parsed=Summary(content="ok"), text="{}", usage_metadata=None)])
    monkeypatch.setattr(llm.genai, "Client", lambda **kwargs: FakeSyncClient(models))

    with pytest.raises(LLMProviderResponseError, match="contagem de tokens"):
        await GeminiLLMProvider("test-key").generate_structured(
            system_prompt="system",
            user_content="notes",
            response_model=Summary,
        )


def test_llm_provider_factory_selects_fake_and_validates_provider() -> None:
    assert isinstance(create_llm_provider(Settings(llm_provider="fake")), FakeLLMProvider)
    with pytest.raises(ValueError, match="não suportado"):
        create_llm_provider(Settings(llm_provider="openai"))


def test_llm_settings_accept_documented_environment_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "45")
    monkeypatch.setenv("LLM_MAX_RETRIES", "3")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")

    settings = Settings()

    assert settings.llm_timeout_seconds == 45
    assert settings.llm_max_retries == 3
    assert settings.gemini_model == "gemini-test"


@pytest.mark.asyncio
async def test_gemini_requires_api_key_without_starting_client() -> None:
    with pytest.raises(LLMProviderUnavailableError, match="DOCFLOW_GEMINI_API_KEY"):
        await GeminiLLMProvider("").generate_structured(
            system_prompt="system",
            user_content="notes",
            response_model=Summary,
        )

