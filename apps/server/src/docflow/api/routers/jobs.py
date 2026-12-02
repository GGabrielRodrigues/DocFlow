from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime
from uuid import UUID, uuid4

from celery import Celery
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.quotas import get_quota_service
from docflow.api.routers.auth import get_current_user
from docflow.api.schemas import APIRequestModel
from docflow.application.ai_consent import (
    AIProcessingDisabledError,
    ensure_ai_processing_enabled,
    is_cloud_ai_job,
)
from docflow.application.usage import QuotaService, media_transcription_seconds
from docflow.core.celery import job_task_name
from docflow.domain.compression import CompressionProfile
from docflow.domain.jobs import JobState, JobType
from docflow.domain.usage import UsageMetric
from docflow.infra.database.models import JobModel, MediaModel, UserModel


class CreateJobRequest(APIRequestModel):
    type: JobType
    media_id: UUID


class VideoCompressionDetails(BaseModel):
    """Perfil e tamanhos antes/depois de um job `VIDEO_COMPRESSION` (WK-09, BE-27).

    `output_*` só aparecem quando o job conclui; a nova mídia é um recurso próprio
    (`GET /api/v1/media/{output_media_id}`) e o original não é alterado (RN-18).
    """

    profile: CompressionProfile
    original_size_bytes: int
    output_media_id: UUID | None = None
    output_filename: str | None = None
    output_size_bytes: int | None = None


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    institution_id: UUID
    type: JobType
    state: JobState
    progress: int
    progress_percent: int
    error: str | None
    attempts: int
    resource_type: str
    resource_id: UUID
    celery_task_id: str | None
    created_at: datetime
    updated_at: datetime
    compression: VideoCompressionDetails | None = None


class JobListResponse(BaseModel):
    items: list[JobResponse]
    total: int


def _compression_details(job: JobModel) -> VideoCompressionDetails | None:
    if job.type != JobType.VIDEO_COMPRESSION.value:
        return None
    payload = job.payload or {}
    result = job.result or {}
    profile = payload.get("profile")
    original_size = result.get("original_size_bytes", payload.get("original_size_bytes"))
    if (
        not isinstance(profile, str)
        or profile not in CompressionProfile.__members__
        or not isinstance(original_size, int)
    ):
        return None
    output_media_id = result.get("output_media_id")
    output_filename = result.get("output_filename")
    output_size = result.get("output_size_bytes")
    return VideoCompressionDetails(
        profile=CompressionProfile(profile),
        original_size_bytes=original_size,
        output_media_id=UUID(output_media_id) if isinstance(output_media_id, str) else None,
        output_filename=output_filename if isinstance(output_filename, str) else None,
        output_size_bytes=output_size if isinstance(output_size, int) else None,
    )


def job_response(job: JobModel) -> JobResponse:
    return JobResponse(
        id=UUID(job.id),
        institution_id=UUID(job.institution_id),
        type=JobType(job.type),
        state=JobState(job.state),
        progress=job.progress,
        progress_percent=job.progress,
        error=job.error,
        attempts=job.attempts,
        resource_type=job.resource_type,
        resource_id=UUID(job.resource_id),
        celery_task_id=job.celery_task_id,
        created_at=job.created_at,
        updated_at=job.updated_at,
        compression=_compression_details(job),
    )


def create_jobs_router(
    session_factory: sessionmaker[Session],
    celery_app: Celery,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])

    def get_tenant_job(db: Session, job_id: UUID, institution_id: str) -> JobModel:
        job = db.scalar(
            select(JobModel).where(
                JobModel.id == str(job_id),
                JobModel.institution_id == institution_id,
            )
        )
        if job is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job não encontrado")
        return job

    def ensure_ai_consent(db: Session, job_type: str, institution_id: str) -> None:
        """RN-15: jobs que enviam conteúdo à IA em nuvem exigem a habilitação da instituição."""
        if not is_cloud_ai_job(job_type):
            return
        try:
            ensure_ai_processing_enabled(db, institution_id)
        except AIProcessingDisabledError as error:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error)) from error

    def publish(job: JobModel) -> str:
        task = celery_app.tasks[job_task_name(job.type)]
        result = task.apply_async(args=[job.id, job.institution_id])
        job.celery_task_id = result.id
        return str(result.id)

    @router.post("", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
    async def create_job(
        payload: CreateJobRequest,
        current_user: UserModel = Depends(get_current_user),
        idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
        quotas: QuotaService = Depends(get_quota_service),
    ) -> JobResponse:
        if payload.type == JobType.VIDEO_COMPRESSION:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Use POST /api/v1/media/{media_id}/compress para escolher o perfil",
            )
        institution_id = current_user.institution_id
        with session_factory() as db:
            media = db.scalar(
                select(MediaModel).where(
                    MediaModel.id == str(payload.media_id),
                    MediaModel.institution_id == institution_id,
                )
            )
            if media is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mídia não encontrada")
            ensure_ai_consent(db, payload.type.value, institution_id)

            existing: JobModel | None = None
            if idempotency_key:
                existing = db.scalar(
                    select(JobModel).where(
                        JobModel.institution_id == institution_id,
                        JobModel.idempotency_key == idempotency_key,
                    )
                )
                if existing is not None and (
                    existing.type != payload.type.value
                    or existing.resource_id != str(payload.media_id)
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Chave de idempotência já utilizada para outro job",
                    )
            if existing is None:
                existing = db.scalar(
                    select(JobModel)
                    .where(
                        JobModel.institution_id == institution_id,
                        JobModel.type == payload.type.value,
                        JobModel.resource_type == "MEDIA",
                        JobModel.resource_id == str(payload.media_id),
                        JobModel.state.in_(("QUEUED", "PROCESSING", "COMPLETED")),
                    )
                    .order_by(JobModel.created_at.desc())
                )
            if existing is not None:
                return job_response(existing)

            if payload.type == JobType.TRANSCRIPTION:
                quotas.ensure_available(
                    db,
                    institution_id,
                    UsageMetric.TRANSCRIPTION_SECONDS,
                    requested=media_transcription_seconds(media),
                )
            job = JobModel(
                id=str(uuid4()),
                institution_id=institution_id,
                requested_by_id=current_user.id,
                type=payload.type.value,
                state=JobState.QUEUED.value,
                progress=0,
                error=None,
                attempts=1,
                resource_type="MEDIA",
                resource_id=str(payload.media_id),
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
                    if existing is not None:
                        return job_response(existing)
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Não foi possível criar o job por conflito de idempotência",
                ) from conflict
            db.refresh(job)
            publish(job)
            db.commit()
            db.refresh(job)
            return job_response(job)

    @router.get("", response_model=JobListResponse)
    async def list_jobs(
        current_user: UserModel = Depends(get_current_user),
        state: JobState | None = None,
        job_type: JobType | None = None,
        media_id: UUID | None = None,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> JobListResponse:
        with session_factory() as db:
            stmt = select(JobModel).where(
                JobModel.institution_id == current_user.institution_id
            )
            if state is not None:
                stmt = stmt.where(JobModel.state == state.value)
            if job_type is not None:
                stmt = stmt.where(JobModel.type == job_type.value)
            if media_id is not None:
                stmt = stmt.where(
                    JobModel.resource_type == "MEDIA",
                    JobModel.resource_id == str(media_id),
                )
            count_stmt = select(JobModel.id).where(
                JobModel.institution_id == current_user.institution_id
            )
            if state is not None:
                count_stmt = count_stmt.where(JobModel.state == state.value)
            if job_type is not None:
                count_stmt = count_stmt.where(JobModel.type == job_type.value)
            if media_id is not None:
                count_stmt = count_stmt.where(
                    JobModel.resource_type == "MEDIA",
                    JobModel.resource_id == str(media_id),
                )
            jobs = list(
                db.scalars(
                    stmt.order_by(JobModel.created_at.desc()).offset(offset).limit(limit)
                ).all()
            )
            total = db.scalar(select(func.count()).select_from(count_stmt.subquery())) or 0
            return JobListResponse(
                items=[job_response(job) for job in jobs],
                total=total,
            )

    @router.get("/{job_id}", response_model=JobResponse)
    async def get_job(
        job_id: UUID,
        current_user: UserModel = Depends(get_current_user),
    ) -> JobResponse:
        with session_factory() as db:
            return job_response(get_tenant_job(db, job_id, current_user.institution_id))

    @router.post("/{job_id}/cancel", response_model=JobResponse)
    async def cancel_job(
        job_id: UUID,
        current_user: UserModel = Depends(get_current_user),
    ) -> JobResponse:
        with session_factory() as db:
            job = get_tenant_job(db, job_id, current_user.institution_id)
            if job.state not in (JobState.QUEUED.value, JobState.PROCESSING.value):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Job {job.state} não pode ser cancelado",
                )
            job.state = JobState.CANCELED.value
            job.error = None
            if job.celery_task_id:
                celery_app.control.revoke(job.celery_task_id)
            db.commit()
            db.refresh(job)
            return job_response(job)

    @router.post("/{job_id}/reprocess", response_model=JobResponse)
    async def reprocess_job(
        job_id: UUID,
        current_user: UserModel = Depends(get_current_user),
    ) -> JobResponse:
        with session_factory() as db:
            job = get_tenant_job(db, job_id, current_user.institution_id)
            if job.state not in (
                JobState.FAILED.value,
                JobState.CANCELED.value,
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Job {job.state} não pode ser reprocessado",
                )
            ensure_ai_consent(db, job.type, current_user.institution_id)
            job.state = JobState.QUEUED.value
            job.progress = 0
            job.error = None
            job.attempts += 1
            job.celery_task_id = None
            db.commit()
            db.refresh(job)
            publish(job)
            db.commit()
            db.refresh(job)
            return job_response(job)

    @router.post("/{job_id}/retry", response_model=JobResponse)
    async def retry_job(
        job_id: UUID,
        current_user: UserModel = Depends(get_current_user),
    ) -> JobResponse:
        return await reprocess_job(job_id, current_user)

    @router.get("/{job_id}/events")
    async def job_events(
        job_id: UUID,
        current_user: UserModel = Depends(get_current_user),
    ) -> StreamingResponse:
        async def stream() -> AsyncIterator[str]:
            last_snapshot: tuple[str, int] | None = None
            for _ in range(300):
                with session_factory() as db:
                    job = get_tenant_job(db, job_id, current_user.institution_id)
                    snapshot = (job.state, job.progress)
                    if snapshot != last_snapshot:
                        data = {
                            "id": job.id,
                            "state": job.state,
                            "progress": job.progress,
                            "progress_percent": job.progress,
                            "error": job.error,
                            "attempts": job.attempts,
                        }
                        yield f"data: {json.dumps(data)}\n\n"
                        last_snapshot = snapshot
                    if job.state in (
                        JobState.COMPLETED.value,
                        JobState.FAILED.value,
                        JobState.CANCELED.value,
                    ):
                        yield "event: close\ndata: {}\n\n"
                        return
                await asyncio.sleep(1)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return router
