"""Porta de persistência das sessões de upload multipart de mídia."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID

from docflow.domain.media import UploadSession


class UploadSessionRepository(Protocol):
    """Guarda as sessões fora do processo da API, para sobreviverem a reinícios e réplicas."""

    def add(self, session: UploadSession) -> None: ...

    def get(self, media_id: UUID) -> UploadSession | None: ...

    def update_status(self, media_id: UUID, status: str) -> None: ...

    def delete(self, media_id: UUID) -> None: ...

    def list_expired(self, now: datetime) -> list[UploadSession]: ...
