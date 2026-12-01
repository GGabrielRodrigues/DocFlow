from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from docflow.core.config import Settings
from docflow.domain.ports.transcription import TranscriptionProvider
from docflow.domain.transcription import (
    TranscriptionInputError,
    TranscriptionProviderRequestError,
    TranscriptionProviderResponseError,
    TranscriptionProviderUnavailableError,
    TranscriptionRateLimitError,
)
from docflow.infra.transcription import (
    DeepgramTranscriptionProvider,
    FakeTranscriptionProvider,
    create_transcription_provider,
)


def _deepgram_response() -> dict[str, object]:
    return {
        "metadata": {"duration": 3.2},
        "results": {
            "channels": [
                {
                    "alternatives": [
                        {
                            "transcript": "Bom dia. Vamos começar.",
                            "confidence": 0.96,
                        }
                    ]
                }
            ],
            "utterances": [
                {
                    "start": 0.1,
                    "end": 1.1,
                    "transcript": "Bom dia.",
                    "speaker": 0,
                    "confidence": 0.98,
                },
                {
                    "start": 1.3,
                    "end": 2.8,
                    "transcript": "Vamos começar.",
                    "speaker": 1,
                    "confidence": 0.94,
                },
            ],
        },
    }


class _AsyncMockTransport(httpx.AsyncBaseTransport):
    def __init__(self, handler: Callable[[httpx.Request], httpx.Response]) -> None:
        self.handler = handler

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        await request.aread()
        return self.handler(request)


def test_fake_provider_is_deterministic_and_satisfies_protocol() -> None:
    provider = FakeTranscriptionProvider()

    assert isinstance(provider, TranscriptionProvider)
    first = asyncio.run(provider.transcribe("missing-one.wav"))
    second = asyncio.run(provider.transcribe("missing-two.wav"))

    assert first == second
    assert first.language == "pt-BR"
    assert len(first.speakers) == 2
    assert [segment.text for segment in first.segments] == [
        "A reunião foi iniciada.",
        "A pauta foi aprovada.",
    ]


def test_provider_factory_selects_fake_and_requires_deepgram_key() -> None:
    assert isinstance(
        create_transcription_provider(Settings(transcription_provider="fake")),
        FakeTranscriptionProvider,
    )

    with pytest.raises(ValueError, match="DEEPGRAM_API_KEY"):
        create_transcription_provider(Settings(transcription_provider="deepgram"))

    assert isinstance(
        create_transcription_provider(
            Settings(transcription_provider="deepgram", deepgram_api_key="test-key")
        ),
        DeepgramTranscriptionProvider,
    )


def test_deepgram_adapter_streams_audio_and_maps_diarized_utterances(
    tmp_path: Path,
) -> None:
    audio_path = tmp_path / "meeting.wav"
    audio_path.write_bytes(b"fake audio")
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=_deepgram_response())

    provider = DeepgramTranscriptionProvider(
        "test-key",
        transport=_AsyncMockTransport(handle),
    )
    assert isinstance(provider, TranscriptionProvider)
    result = asyncio.run(
        provider.transcribe(str(audio_path), language="pt-BR", expected_speakers=2)
    )

    request = requests[0]
    query = parse_qs(urlparse(str(request.url)).query)
    assert request.headers["Authorization"] == "Token test-key"
    assert request.headers["Content-Type"] == "audio/wav"
    assert request.headers["Content-Length"] == str(len(b"fake audio"))
    assert request.read() == b"fake audio"
    assert query == {
        "model": ["nova-3"],
        "language": ["pt-BR"],
        "diarize": ["true"],
        "punctuate": ["true"],
        "smart_format": ["true"],
        "utterances": ["true"],
    }
    assert result.text == "Bom dia. Vamos começar."
    assert result.duration_seconds == 3.2
    assert [speaker.name for speaker in result.speakers] == ["Falante 1", "Falante 2"]
    assert [(segment.start_ms, segment.end_ms) for segment in result.segments] == [
        (100, 1100),
        (1300, 2800),
    ]
    assert [segment.speaker_id for segment in result.segments] == [
        speaker.id for speaker in result.speakers
    ]
    assert [segment.confidence for segment in result.segments] == [0.98, 0.94]


def test_deepgram_adapter_maps_word_level_response_when_utterances_are_missing(
    tmp_path: Path,
) -> None:
    audio_path = tmp_path / "meeting.wav"
    audio_path.write_bytes(b"fake audio")

    provider = DeepgramTranscriptionProvider(
        "test-key",
        transport=_AsyncMockTransport(
            lambda request: httpx.Response(
                200,
                json={
                    "metadata": {"duration": 1.5},
                    "results": {
                        "channels": [
                            {
                                "alternatives": [
                                    {
                                        "transcript": "Olá, mundo.",
                                        "words": [
                                            {
                                                "word": "Ola",
                                                "punctuated_word": "Olá,",
                                                "start": 0.1,
                                                "end": 0.4,
                                                "confidence": 0.8,
                                                "speaker": 2,
                                            },
                                            {
                                                "word": "mundo",
                                                "punctuated_word": "mundo.",
                                                "start": 0.5,
                                                "end": 1.0,
                                                "confidence": 1.0,
                                                "speaker": 2,
                                            },
                                        ],
                                    }
                                ]
                            }
                        ],
                        "utterances": [],
                    },
                },
            )
        ),
    )

    result = asyncio.run(provider.transcribe(str(audio_path)))

    assert len(result.segments) == 1
    assert result.segments[0].text == "Olá, mundo."
    assert result.segments[0].confidence == pytest.approx(0.9)
    assert result.segments[0].speaker_id == result.speakers[0].id
    assert result.speakers[0].name == "Falante 1"


def test_deepgram_adapter_exposes_rate_limit_retry_after(tmp_path: Path) -> None:
    audio_path = tmp_path / "meeting.wav"
    audio_path.write_bytes(b"fake audio")
    provider = DeepgramTranscriptionProvider(
        "test-key",
        transport=_AsyncMockTransport(
            lambda request: httpx.Response(429, headers={"Retry-After": "7"})
        ),
    )

    with pytest.raises(TranscriptionRateLimitError) as error:
        asyncio.run(provider.transcribe(str(audio_path)))

    assert error.value.retry_after_seconds == 7


@pytest.mark.parametrize(
    "status_code, exception_type",
    [
        (401, TranscriptionProviderRequestError),
        (413, TranscriptionInputError),
        (503, TranscriptionProviderUnavailableError),
    ],
)
def test_deepgram_adapter_maps_http_errors(
    tmp_path: Path,
    status_code: int,
    exception_type: type[Exception],
) -> None:
    audio_path = tmp_path / "meeting.wav"
    audio_path.write_bytes(b"fake audio")
    provider = DeepgramTranscriptionProvider(
        "test-key",
        transport=_AsyncMockTransport(lambda request: httpx.Response(status_code)),
    )

    with pytest.raises(exception_type):
        asyncio.run(provider.transcribe(str(audio_path)))


def test_deepgram_adapter_rejects_file_size_before_request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audio_path = tmp_path / "meeting.wav"
    audio_path.write_bytes(b"too large")
    monkeypatch.setattr(DeepgramTranscriptionProvider, "MAX_AUDIO_BYTES", 4)
    provider = DeepgramTranscriptionProvider(
        "test-key",
        transport=_AsyncMockTransport(
            lambda request: pytest.fail("A requisição não deveria ser enviada")
        ),
    )

    with pytest.raises(TranscriptionInputError, match="2 GB"):
        asyncio.run(provider.transcribe(str(audio_path)))


def test_deepgram_adapter_rejects_malformed_provider_response(
    tmp_path: Path,
) -> None:
    audio_path = tmp_path / "meeting.wav"
    audio_path.write_bytes(b"fake audio")
    provider = DeepgramTranscriptionProvider(
        "test-key",
        transport=_AsyncMockTransport(lambda request: httpx.Response(200, json={})),
    )

    with pytest.raises(TranscriptionProviderResponseError):
        asyncio.run(provider.transcribe(str(audio_path)))


def test_deepgram_adapter_maps_network_errors(tmp_path: Path) -> None:
    audio_path = tmp_path / "meeting.wav"
    audio_path.write_bytes(b"fake audio")
    provider = DeepgramTranscriptionProvider(
        "test-key",
        transport=_AsyncMockTransport(
            lambda request: (_ for _ in ()).throw(httpx.ConnectError("offline"))
        ),
    )

    with pytest.raises(TranscriptionProviderUnavailableError):
        asyncio.run(provider.transcribe(str(audio_path)))
