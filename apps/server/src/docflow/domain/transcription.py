from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from uuid import UUID


class TranscriptEditImmutableError(RuntimeError):
    """Raised when an existing transcript edit record is changed or deleted."""


class TranscriptionProviderError(RuntimeError):
    pass


class TranscriptionProviderUnavailableError(TranscriptionProviderError):
    pass


class TranscriptionProviderRequestError(TranscriptionProviderError):
    pass


class TranscriptionProviderResponseError(TranscriptionProviderError):
    pass


class TranscriptionRateLimitError(TranscriptionProviderError):
    def __init__(self, message: str, retry_after_seconds: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class TranscriptionInputError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class TranscriptionSpeaker:
    id: UUID
    name: str


@dataclass(frozen=True, slots=True)
class TranscriptSegment:
    start_ms: int
    end_ms: int
    text: str
    speaker_id: UUID | None
    confidence: float | None

    def __post_init__(self) -> None:
        if self.start_ms < 0 or self.end_ms <= self.start_ms:
            raise ValueError("Os tempos do segmento de transcrição são inválidos")
        if not self.text.strip() or len(self.text) > 10_000:
            raise ValueError("O texto do segmento deve ter entre 1 e 10.000 caracteres")
        if self.confidence is not None and (
            not isfinite(self.confidence) or not 0 <= self.confidence <= 1
        ):
            raise ValueError("A confiança do segmento deve estar entre 0 e 1")


@dataclass(frozen=True, slots=True)
class TranscriptionResult:
    language: str
    text: str
    duration_seconds: float
    speakers: tuple[TranscriptionSpeaker, ...]
    segments: tuple[TranscriptSegment, ...]

    def __post_init__(self) -> None:
        if not self.language.strip():
            raise ValueError("O idioma da transcrição é obrigatório")
        if not isfinite(self.duration_seconds) or self.duration_seconds <= 0:
            raise ValueError("A duração da transcrição deve ser positiva")
        speaker_ids = {speaker.id for speaker in self.speakers}
        if len(speaker_ids) != len(self.speakers):
            raise ValueError("Os IDs dos falantes devem ser únicos")
        if any(
            segment.speaker_id is not None and segment.speaker_id not in speaker_ids
            for segment in self.segments
        ):
            raise ValueError("O segmento referencia um falante inexistente")
