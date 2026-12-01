from __future__ import annotations

import asyncio
import mimetypes
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import isfinite
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx

from docflow.core.config import Settings
from docflow.domain.ports.transcription import TranscriptionProvider
from docflow.domain.transcription import (
    TranscriptionInputError,
    TranscriptionProviderError,
    TranscriptionProviderRequestError,
    TranscriptionProviderResponseError,
    TranscriptionProviderUnavailableError,
    TranscriptionRateLimitError,
    TranscriptionResult,
    TranscriptionSpeaker,
    TranscriptSegment,
)

MAX_DEEPGRAM_AUDIO_BYTES = 2 * 1024 * 1024 * 1024

# Mapeamento fixo: mimetypes depende do /etc/mime.types do SO (ex.: Linux devolve
# "audio/x-wav" e Windows "audio/wav"), o que tornava a requisição não determinística.
AUDIO_CONTENT_TYPES = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
    ".webm": "audio/webm",
}


def _audio_content_type(path: Path) -> str:
    known = AUDIO_CONTENT_TYPES.get(path.suffix.lower())
    return known or mimetypes.guess_type(path.name)[0] or "application/octet-stream"

_FAKE_SPEAKER_1 = UUID("00000000-0000-4000-8000-000000000001")
_FAKE_SPEAKER_2 = UUID("00000000-0000-4000-8000-000000000002")
_FAKE_RESULT = TranscriptionResult(
    language="pt-BR",
    text="A reunião foi iniciada. A pauta foi aprovada.",
    duration_seconds=2.4,
    speakers=(
        TranscriptionSpeaker(_FAKE_SPEAKER_1, "Falante 1"),
        TranscriptionSpeaker(_FAKE_SPEAKER_2, "Falante 2"),
    ),
    segments=(
        TranscriptSegment(0, 1200, "A reunião foi iniciada.", _FAKE_SPEAKER_1, 0.99),
        TranscriptSegment(1200, 2400, "A pauta foi aprovada.", _FAKE_SPEAKER_2, 0.98),
    ),
)


@dataclass(slots=True)
class FakeTranscriptionProvider:
    calls: list[tuple[str, str, int | None]] = field(default_factory=list)

    async def transcribe(
        self,
        audio_path: str,
        *,
        language: str = "pt-BR",
        expected_speakers: int | None = None,
    ) -> TranscriptionResult:
        self.calls.append((audio_path, language, expected_speakers))
        if language != _FAKE_RESULT.language:
            return TranscriptionResult(
                language=language,
                text=_FAKE_RESULT.text,
                duration_seconds=_FAKE_RESULT.duration_seconds,
                speakers=_FAKE_RESULT.speakers,
                segments=_FAKE_RESULT.segments,
            )
        return _FAKE_RESULT


class DeepgramTranscriptionProvider:
    MAX_AUDIO_BYTES = MAX_DEEPGRAM_AUDIO_BYTES

    def __init__(
        self,
        api_key: str,
        *,
        endpoint: str = "https://api.deepgram.com/v1/listen",
        model: str = "nova-3",
        timeout_seconds: float = 600,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("A chave de API do Deepgram é obrigatória")
        self.api_key = api_key
        self.endpoint = endpoint
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    async def transcribe(
        self,
        audio_path: str,
        *,
        language: str = "pt-BR",
        expected_speakers: int | None = None,
    ) -> TranscriptionResult:
        """Transcreve com diarização automática; Deepgram não aceita a contagem esperada."""
        if expected_speakers is not None and expected_speakers < 1:
            raise TranscriptionInputError("O número esperado de falantes deve ser positivo")
        path = Path(audio_path)
        try:
            if not path.is_file():
                raise TranscriptionInputError("O arquivo de áudio não foi encontrado")
            file_size = path.stat().st_size
            if file_size <= 0:
                raise TranscriptionInputError("O arquivo de áudio está vazio")
            if file_size > self.MAX_AUDIO_BYTES:
                raise TranscriptionInputError(
                    "O arquivo de áudio excede o limite de 2 GB do Deepgram"
                )
        except OSError as error:
            raise TranscriptionInputError("Não foi possível ler o arquivo de áudio") from error

        content_type = _audio_content_type(path)
        params = {
            "model": self.model,
            "language": language,
            "diarize": "true",
            "punctuate": "true",
            "smart_format": "true",
            "utterances": "true",
        }
        try:
            response = await asyncio.to_thread(
                self._post_file,
                path,
                content_type,
                params,
            )
        except httpx.TimeoutException as error:
            raise TranscriptionProviderUnavailableError(
                "O Deepgram excedeu o tempo limite de transcrição"
            ) from error
        except httpx.TransportError as error:
            raise TranscriptionProviderUnavailableError(
                "Não foi possível conectar ao Deepgram"
            ) from error

        if response.status_code == 429:
            raise TranscriptionRateLimitError(
                "O Deepgram limitou as requisições; tente novamente mais tarde",
                _retry_after_seconds(response.headers.get("Retry-After")),
            )
        if response.status_code == 413:
            raise TranscriptionInputError(
                "O arquivo de áudio excede o limite de tamanho do Deepgram"
            )
        if response.status_code == 408 or response.status_code >= 500:
            raise TranscriptionProviderUnavailableError(
                f"O Deepgram está temporariamente indisponível (HTTP {response.status_code})"
            )
        if not response.is_success:
            raise TranscriptionProviderRequestError(
                f"O Deepgram rejeitou a solicitação (HTTP {response.status_code})"
            )
        try:
            payload = response.json()
        except ValueError as error:
            raise TranscriptionProviderResponseError(
                "O Deepgram retornou uma resposta inválida"
            ) from error
        return _map_deepgram_response(payload, language)

    def _post_file(
        self,
        path: Path,
        content_type: str,
        params: dict[str, str],
    ) -> httpx.Response:
        try:
            with path.open("rb") as audio_file:
                file_size = os.fstat(audio_file.fileno()).st_size
                if file_size <= 0:
                    raise TranscriptionInputError("O arquivo de áudio está vazio")
                if file_size > self.MAX_AUDIO_BYTES:
                    raise TranscriptionInputError(
                        "O arquivo de áudio excede o limite de 2 GB do Deepgram"
                    )
                with httpx.Client(
                    timeout=self.timeout_seconds,
                    transport=self.transport,
                ) as client:
                    return client.post(
                        self.endpoint,
                        params=params,
                        headers={
                            "Authorization": f"Token {self.api_key}",
                            "Content-Type": content_type,
                        },
                        content=audio_file,
                    )
        except OSError as error:
            raise TranscriptionInputError(
                "Não foi possível ler o arquivo de áudio"
            ) from error


def create_transcription_provider(settings: Settings) -> TranscriptionProvider:
    provider = settings.transcription_provider.strip().lower()
    if provider == "fake":
        return FakeTranscriptionProvider()
    if provider == "deepgram":
        if not settings.deepgram_api_key:
            raise ValueError("Configure DOCFLOW_DEEPGRAM_API_KEY para usar o Deepgram")
        return DeepgramTranscriptionProvider(
            settings.deepgram_api_key,
            endpoint=settings.deepgram_api_url,
            model=settings.deepgram_model,
            timeout_seconds=settings.deepgram_timeout_seconds,
        )
    raise ValueError(f"Provedor de transcrição não suportado: {provider}")


def _map_deepgram_response(payload: Any, language: str) -> TranscriptionResult:
    try:
        metadata = payload["metadata"]
        results = payload["results"]
        channels = results["channels"]
        alternative = channels[0]["alternatives"][0] if channels else {}
        duration_seconds = _number(metadata["duration"], "duration")
        transcript = alternative.get("transcript", "")
        if not isinstance(transcript, str):
            raise ValueError("transcript não é texto")

        speaker_ids: dict[str, UUID] = {}
        segments: list[TranscriptSegment] = []
        utterances = results.get("utterances")
        if isinstance(utterances, list) and utterances:
            for utterance in utterances:
                if not isinstance(utterance, dict):
                    raise ValueError("utterance inválida")
                text = utterance.get("transcript")
                if not isinstance(text, str) or not text.strip():
                    continue
                speaker_id = _map_speaker(utterance.get("speaker"), speaker_ids)
                segments.append(
                    _segment(
                        utterance["start"],
                        utterance["end"],
                        text,
                        speaker_id,
                        utterance.get("confidence"),
                    )
                )
        if not segments:
            words = alternative.get("words", [])
            if not isinstance(words, list):
                raise ValueError("words inválido")
            segments = _segments_from_words(words, speaker_ids)
        if not segments and transcript.strip():
            segments.append(
                _segment(
                    0,
                    duration_seconds,
                    transcript,
                    None,
                    alternative.get("confidence"),
                )
            )
        if not transcript:
            transcript = " ".join(segment.text for segment in segments)
        speakers = tuple(
            TranscriptionSpeaker(speaker_id, f"Falante {index}")
            for index, speaker_id in enumerate(speaker_ids.values(), start=1)
        )
        return TranscriptionResult(
            language=language,
            text=transcript,
            duration_seconds=duration_seconds,
            speakers=speakers,
            segments=tuple(segments),
        )
    except TranscriptionProviderError:
        raise
    except (IndexError, KeyError, OverflowError, TypeError, ValueError) as error:
        raise TranscriptionProviderResponseError(
            "A resposta do Deepgram não contém uma transcrição válida"
        ) from error


def _segments_from_words(
    words: list[Any],
    speaker_ids: dict[str, UUID],
) -> list[TranscriptSegment]:
    segments: list[TranscriptSegment] = []
    current: list[dict[str, Any]] = []
    current_speaker: UUID | None = None

    def append_current() -> None:
        if not current:
            return
        word_texts = [
            str(word.get("punctuated_word") or word.get("word") or "").strip()
            for word in current
        ]
        text = " ".join(word for word in word_texts if word)
        if text:
            confidences = [
                _number(word["confidence"], "confidence")
                for word in current
                if word.get("confidence") is not None
            ]
            confidence = sum(confidences) / len(confidences) if confidences else None
            segments.append(
                _segment(
                    current[0]["start"],
                    current[-1]["end"],
                    text,
                    current_speaker,
                    confidence,
                )
            )
        current.clear()

    for word in words:
        if not isinstance(word, dict):
            raise ValueError("word inválida")
        speaker_id = _map_speaker(word.get("speaker"), speaker_ids)
        if current and speaker_id != current_speaker:
            append_current()
        if not current:
            current_speaker = speaker_id
        current.append(word)
    append_current()
    return segments


def _map_speaker(provider_speaker: Any, speakers: dict[str, UUID]) -> UUID | None:
    if provider_speaker is None:
        return None
    if isinstance(provider_speaker, bool) or not isinstance(provider_speaker, (int, str)):
        raise ValueError("speaker inválido")
    key = str(provider_speaker)
    if key not in speakers:
        speakers[key] = uuid4()
    return speakers[key]


def _segment(
    start: Any,
    end: Any,
    text: str,
    speaker_id: UUID | None,
    confidence: Any,
) -> TranscriptSegment:
    start_seconds = _number(start, "start")
    end_seconds = _number(end, "end")
    if end_seconds <= start_seconds:
        raise ValueError("end deve ser maior que start")
    return TranscriptSegment(
        start_ms=round(start_seconds * 1000),
        end_ms=max(round(end_seconds * 1000), round(start_seconds * 1000) + 1),
        text=text,
        speaker_id=speaker_id,
        confidence=_number(confidence, "confidence") if confidence is not None else None,
    )


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} não é numérico")
    result = float(value)
    if not isfinite(result) or result < 0:
        raise ValueError(f"{field} está fora dos limites")
    return result


def _retry_after_seconds(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        seconds = float(value)
        return max(0.0, seconds) if isfinite(seconds) else None
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=UTC)
            return max(0.0, (retry_at - datetime.now(UTC)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None
