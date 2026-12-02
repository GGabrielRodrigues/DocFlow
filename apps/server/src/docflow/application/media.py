from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID, uuid4

from celery import Task

from docflow.domain.media import UPLOAD_SESSION_TTL, UploadRequest, UploadSession
from docflow.domain.ports.media_uploads import UploadSessionRepository
from docflow.infra.storage import ObjectStorage, StorageError

__all__ = [
    "CeleryMetadataValidationWorker",
    "InMemoryMetadataValidationWorker",
    "InMemoryUploadSessionRepository",
    "MediaUploadService",
    "MetadataEnqueueError",
    "MetadataValidationWorker",
    "UploadSession",
]


class MetadataValidationWorker(Protocol):
    def enqueue(self, media_id: UUID) -> None: ...


class MetadataEnqueueError(RuntimeError):
    pass


@dataclass(slots=True)
class CeleryMetadataValidationWorker:
    task: Task

    def enqueue(self, media_id: UUID) -> None:
        try:
            self.task.apply_async(args=[str(media_id)], queue="io")
        except Exception as error:
            raise MetadataEnqueueError("Não foi possível iniciar a validação da mídia") from error


@dataclass(slots=True)
class InMemoryMetadataValidationWorker:
    jobs: list[UUID]

    def enqueue(self, media_id: UUID) -> None:
        self.jobs.append(media_id)


@dataclass(slots=True)
class InMemoryUploadSessionRepository:
    """Repositório em memória para testes unitários; a API usa o repositório SQL."""

    sessions: dict[UUID, UploadSession] = field(default_factory=dict)

    def add(self, session: UploadSession) -> None:
        self.sessions[session.media_id] = session

    def get(self, media_id: UUID) -> UploadSession | None:
        return self.sessions.get(media_id)

    def update_status(self, media_id: UUID, status: str) -> None:
        session = self.sessions.get(media_id)
        if session is not None:
            self.sessions[media_id] = replace(session, status=status)

    def delete(self, media_id: UUID) -> None:
        self.sessions.pop(media_id, None)

    def list_expired(self, now: datetime) -> list[UploadSession]:
        return [session for session in self.sessions.values() if session.is_expired(now)]


class MediaUploadService:
    def __init__(
        self,
        storage: ObjectStorage,
        bucket: str = "media-raw",
        metadata_worker: MetadataValidationWorker | None = None,
        sessions: UploadSessionRepository | None = None,
        *,
        session_ttl: timedelta = UPLOAD_SESSION_TTL,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.storage = storage
        self.bucket = bucket
        self.sessions: UploadSessionRepository = sessions or InMemoryUploadSessionRepository()
        self.metadata_worker = metadata_worker or InMemoryMetadataValidationWorker([])
        self.session_ttl = session_ttl
        self.clock = clock

    def start(
        self,
        institution_id: UUID,
        request: UploadRequest,
        author_id: UUID | None = None,
    ) -> UploadSession:
        media_id = uuid4()
        key = f"{institution_id}/{media_id}/{request.filename}"
        upload_id = self.storage.create_multipart_upload(
            bucket=self.bucket, key=key, content_type=request.content_type
        )
        now = self.clock()
        session = UploadSession(
            media_id=media_id,
            institution_id=institution_id,
            request=request,
            upload_id=upload_id,
            key=key,
            bucket=self.bucket,
            author_id=author_id,
            created_at=now,
            expires_at=now + self.session_ttl,
        )
        self.sessions.add(session)
        return session

    def find(self, media_id: UUID) -> UploadSession | None:
        """Devolve a sessão ativa; sessões expiradas contam como inexistentes."""
        session = self.sessions.get(media_id)
        if session is None or session.is_expired(self.clock()):
            return None
        return session

    def presign_parts(self, media_id: UUID, part_numbers: list[int]) -> list[dict[str, object]]:
        session = self._get(media_id)
        return [
            {
                "part_number": part_number,
                "url": self.storage.presign_part(
                    bucket=session.bucket,
                    key=session.key,
                    upload_id=session.upload_id,
                    part_number=part_number,
                ),
            }
            for part_number in part_numbers
        ]

    def complete(self, media_id: UUID, parts: list[dict[str, object]]) -> UploadSession:
        session = self._get(media_id)
        expected_parts = set(range(1, session.request.total_parts + 1))
        received_parts = {part.get("part_number") for part in parts}
        if received_parts != expected_parts:
            raise ValueError("Todas as partes do upload devem ser informadas")
        self.storage.complete_multipart_upload(
            bucket=session.bucket, key=session.key, upload_id=session.upload_id, parts=parts
        )
        self.sessions.update_status(media_id, "PROCESSING")
        return replace(session, status="PROCESSING")

    def enqueue_validation(self, media_id: UUID) -> None:
        self.metadata_worker.enqueue(media_id)

    def abort(self, media_id: UUID) -> None:
        session = self._get(media_id)
        self.storage.abort_multipart_upload(
            bucket=session.bucket, key=session.key, upload_id=session.upload_id
        )
        self.sessions.delete(media_id)

    def _get(self, media_id: UUID) -> UploadSession:
        session = self.find(media_id)
        if session is None:
            raise ValueError("Upload não encontrado")
        return session

    def cleanup_expired_sessions(self) -> list[UUID]:
        """Descarta sessões expiradas e aborta no storage os multiparts ainda abertos.

        Chamável pelo job agendado da WK-11; devolve os ``media_id`` descartados para que
        o chamador marque as mídias que ficaram em ``UPLOADING``.
        """
        removed: list[UUID] = []
        for session in self.sessions.list_expired(self.clock()):
            if session.status == "UPLOADING":
                try:
                    self.storage.abort_multipart_upload(
                        bucket=session.bucket, key=session.key, upload_id=session.upload_id
                    )
                except (StorageError, NotImplementedError):
                    # A regra de ciclo de vida do bucket também descarta as partes órfãs.
                    pass
            self.sessions.delete(session.media_id)
            removed.append(session.media_id)
        return removed
