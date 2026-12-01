from __future__ import annotations

from typing import Protocol, runtime_checkable

from docflow.domain.transcription import TranscriptionResult


@runtime_checkable
class TranscriptionProvider(Protocol):
    """Porta de transcrição; expected_speakers é uma dica opcional ao provedor."""

    async def transcribe(
        self,
        audio_path: str,
        *,
        language: str = "pt-BR",
        expected_speakers: int | None = None,
    ) -> TranscriptionResult: ...
