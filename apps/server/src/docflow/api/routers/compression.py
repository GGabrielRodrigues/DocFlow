"""Solicitação de compressão de vídeo (BE-27, RF-08, RN-18)."""

from __future__ import annotations

from uuid import UUID, uuid4

from celery import Celery
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.api.routers.jobs import JobResponse, job_response
from docflow.application.media_access import can_access_media
from docflow.core.celery import VIDEO_COMPRESSION_TASK
from docflow.domain.compression import (
    CompressionInputError,
    CompressionProfile,
    validate_compression_source,
)
from docflow.domain.jobs import JobState, JobType
from docflow.infra.database.models import JobModel, MediaModel, UserModel


class CompressionRequest(BaseModel):
    profile: CompressionProfile


def _same_request(job: JobModel, media_id: UUID, profile: CompressionProfile) -> bool:
    return (
        job.type == JobType.VIDEO_COMPRESSION.value
        and job.resource_type == "MEDIA"
        and job.resource_id == str(media_id)
        and (job.payload or {}).get("profile") == profile.value
    )


def create_compression_requests_router(
    session_factory: sessionmaker[Session],
    celery_app: Celery,
) -> APIRouter:
    router = APIRouter(prefix="/media", tags=["media"])

    @router.post(
        "/{media_id}/compress",
        response_model=JobResponse,
        status_code=status.HTTP_202_ACCEPTED,
    )
    def request_compression(
        media_id: UUID,
        payload: CompressionRequest,
        current_user: UserModel = Depends(get_current_user),
        idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    ) -> JobResponse:
        """Enfileira a compressão na fila `cpu`; a saída é sempre uma nova mídia.

        A mesma mídia com o mesmo perfil devolve o job em andamento ou já concluído
        (perfis diferentes geram jobs diferentes). `Idempotency-Key` reaproveitada para
        outra mídia ou outro perfil retorna `409`.
        """
        institution_id = current_user.institution_id
        with session_factory() as db:
            media = db.scalar(
                select(MediaModel).where(
                    MediaModel.id == str(media_id),
                    MediaModel.institution_id == institution_id,
                )
            )
            if media is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Mídia não encontrada",
                )
            if not can_access_media(
                db,
                media,
                UUID(institution_id),
                current_user.id,
                current_user.role,
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Acesso à mídia negado",
                )
            if media.status != "READY":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Mídia indisponível para compressão (status: {media.status})",
                )
            try:
                validate_compression_source(
                    payload.profile,
                    status=media.status,
                    has_audio=media.has_audio,
                    video_codec=media.video_codec,
                )
            except CompressionInputError as error:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=str(error),
                ) from error

            existing: JobModel | None = None
            if idempotency_key:
                existing = db.scalar(
                    select(JobModel).where(
                        JobModel.institution_id == institution_id,
                        JobModel.idempotency_key == idempotency_key,
                    )
                )
                if existing is not None and not _same_request(existing, media_id, payload.profile):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Chave de idempotência já utilizada para outra solicitação",
                    )
            if existing is None:
                candidates = db.scalars(
                    select(JobModel)
                    .where(
                        JobModel.institution_id == institution_id,
                        JobModel.type == JobType.VIDEO_COMPRESSION.value,
                        JobModel.resource_type == "MEDIA",
                        JobModel.resource_id == str(media_id),
                        JobModel.state.in_(
                            (
                                JobState.QUEUED.value,
                                JobState.PROCESSING.value,
                                JobState.COMPLETED.value,
                            )
                        ),
                    )
                    .order_by(JobModel.created_at.desc())
                ).all()
                existing = next(
                    (job for job in candidates if _same_request(job, media_id, payload.profile)),
                    None,
                )
            if existing is not None:
                return job_response(existing)

            job = JobModel(
                id=str(uuid4()),
                institution_id=institution_id,
                requested_by_id=current_user.id,
                type=JobType.VIDEO_COMPRESSION.value,
                state=JobState.QUEUED.value,
                progress=0,
                error=None,
                attempts=1,
                # O job pertence à mídia original: `GET /jobs?media_id=` continua achando-o.
                resource_type="MEDIA",
                resource_id=str(media_id),
                payload={
                    "profile": payload.profile.value,
                    "original_size_bytes": media.size_bytes,
                },
                idempotency_key=idempotency_key,
            )
            db.add(job)
            try:
                db.commit()
            except IntegrityError as conflict:
                db.rollback()
                if idempotency_key:
                    existing = db.scalar(
                        select(JobModel).where(
                            JobModel.institution_id == institution_id,
                            JobModel.idempotency_key == idempotency_key,
                        )
                    )
                    if existing is not None and _same_request(existing, media_id, payload.profile):
                        return job_response(existing)
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Não foi possível criar o job por conflito de idempotência",
                ) from conflict
            db.refresh(job)
            result = celery_app.tasks[VIDEO_COMPRESSION_TASK].apply_async(
                args=[job.id, job.institution_id]
            )
            job.celery_task_id = result.id
            db.commit()
            db.refresh(job)
            return job_response(job)

    return router
