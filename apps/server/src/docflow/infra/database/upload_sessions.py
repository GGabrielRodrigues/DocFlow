"""Repositório SQL das sessões de upload multipart (BE-28)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from docflow.domain.media import UploadRequest, UploadSession
from docflow.infra.database.models import MediaUploadSessionModel


def _aware(value: datetime) -> datetime:
    # O SQLite devolve datetimes sem fuso; todos são gravados em UTC.
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _to_domain(model: MediaUploadSessionModel) -> UploadSession:
    filename = model.original_filename
    return UploadSession(
        media_id=UUID(model.media_id),
        institution_id=UUID(model.institution_id),
        request=UploadRequest(
            filename=filename,
            content_type=model.content_type,
            size_bytes=model.size_bytes,
            duration_seconds=model.declared_duration_seconds,
            extension=filename.rsplit(".", 1)[-1].lower() if "." in filename else "",
            total_parts=model.total_parts,
        ),
        upload_id=model.multipart_upload_id,
        key=model.storage_key,
        status=model.status,
        bucket=model.storage_bucket,
        author_id=UUID(model.author_id) if model.author_id else None,
        created_at=_aware(model.created_at),
        expires_at=_aware(model.expires_at),
    )


class SqlAlchemyUploadSessionRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.session_factory = session_factory

    def add(self, session: UploadSession) -> None:
        if session.expires_at is None:
            raise ValueError("A sessão de upload precisa de uma data de expiração")
        with self.session_factory() as db:
            db.add(
                MediaUploadSessionModel(
                    media_id=str(session.media_id),
                    institution_id=str(session.institution_id),
                    author_id=str(session.author_id) if session.author_id else None,
                    storage_bucket=session.bucket,
                    storage_key=session.key,
                    multipart_upload_id=session.upload_id,
                    original_filename=session.request.filename,
                    content_type=session.request.content_type,
                    size_bytes=session.request.size_bytes,
                    declared_duration_seconds=session.request.duration_seconds,
                    total_parts=session.request.total_parts,
                    status=session.status,
                    created_at=session.created_at or datetime.now(UTC),
                    expires_at=session.expires_at,
                )
            )
            db.commit()

    def get(self, media_id: UUID) -> UploadSession | None:
        with self.session_factory() as db:
            model = db.get(MediaUploadSessionModel, str(media_id))
            return _to_domain(model) if model is not None else None

    def update_status(self, media_id: UUID, status: str) -> None:
        with self.session_factory() as db:
            model = db.get(MediaUploadSessionModel, str(media_id))
            if model is not None:
                model.status = status
                db.commit()

    def delete(self, media_id: UUID) -> None:
        with self.session_factory() as db:
            model = db.get(MediaUploadSessionModel, str(media_id))
            if model is not None:
                db.delete(model)
                db.commit()

    def list_expired(self, now: datetime) -> list[UploadSession]:
        with self.session_factory() as db:
            models = db.scalars(
                select(MediaUploadSessionModel).where(MediaUploadSessionModel.expires_at <= now)
            )
            return [_to_domain(model) for model in models]
