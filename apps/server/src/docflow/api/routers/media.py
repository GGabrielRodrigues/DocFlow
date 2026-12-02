from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.quotas import get_quota_service, notify_quota_alerts
from docflow.api.routers.auth import get_current_user
from docflow.api.schemas import APIRequestModel
from docflow.application.media import MediaUploadService, MetadataEnqueueError, UploadSession
from docflow.application.media_access import can_access_media, latest_transcript_ids
from docflow.application.usage import QuotaService
from docflow.domain.audit import AuditAction, AuditResourceType
from docflow.domain.media import MediaValidationError, UploadRequest
from docflow.domain.usage import QuotaAlert, UsageMetric
from docflow.infra.database.models import (
    AuditLogModel,
    MediaModel,
    MediaShareModel,
    UserModel,
)
from docflow.infra.storage import StorageError


class UploadInitRequest(APIRequestModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=100)
    size_bytes: int = Field(gt=0, strict=True)
    duration_seconds: int = Field(gt=0, strict=True)


class UploadInitResponse(BaseModel):
    media_id: UUID
    upload_id: str
    part_size: int
    total_parts: int
    status: str


class PresignPartsRequest(APIRequestModel):
    part_numbers: list[Annotated[int, Field(ge=1, strict=True)]] = Field(
        min_length=1,
        max_length=10000,
    )


class PresignPartsResponse(BaseModel):
    parts: list[dict[str, object]]


class UploadPartRequest(APIRequestModel):
    part_number: int = Field(ge=1, strict=True)
    etag: str = Field(min_length=1, max_length=255)


class CompleteUploadRequest(APIRequestModel):
    parts: list[UploadPartRequest] = Field(min_length=1, max_length=10000)


class UploadStatusResponse(BaseModel):
    media_id: UUID
    status: str
    validation_error: str | None = None


class MediaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    institution_id: UUID
    author_id: UUID | None = None
    original_filename: str
    content_type: str
    size_bytes: int
    declared_duration_seconds: int
    duration_seconds: float | None = None
    audio_codec: str | None = None
    video_codec: str | None = None
    width: int | None = None
    height: int | None = None
    has_audio: bool | None = None
    validation_error: str | None = None
    status: str
    created_at: datetime
    latest_transcript_id: UUID | None = None
    # Mídia gerada por compressão (WK-09): aponta para a original, preservada (RN-18).
    source_media_id: UUID | None = None


class MediaDetailResponse(MediaResponse):
    preview_url: str | None
    download_url: str | None
    expires_in: int


class MediaListResponse(BaseModel):
    items: list[MediaResponse]
    total: int


class MediaShareRequest(APIRequestModel):
    user_id: UUID


class MediaShareResponse(BaseModel):
    media_id: UUID
    user_id: UUID


def _optional_uuid(value: str | None) -> UUID | None:
    return UUID(value) if value else None


def create_media_router(
    session_factory: sessionmaker[Session],
    upload_service: MediaUploadService,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/media", tags=["media"])

    def forbidden() -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso à mídia negado",
        )

    def media_audit_event(
        action: AuditAction,
        media: MediaModel,
        current_user: UserModel,
        request: Request,
    ) -> AuditLogModel:
        return AuditLogModel(
            institution_id=media.institution_id,
            user_id=current_user.id,
            action=action.value,
            resource_type=AuditResourceType.MEDIA.value,
            resource_id=media.id,
            details={
                "filename": media.original_filename,
                "content_type": media.content_type,
                "size_bytes": media.size_bytes,
            },
            ip_address=request.client.host if request.client else None,
        )

    def can_manage(media: MediaModel, current_user: UserModel) -> bool:
        return media.institution_id == current_user.institution_id and (
            media.author_id == current_user.id or current_user.role.upper() == "ADMIN"
        )

    def can_manage_upload(session: UploadSession, current_user: UserModel) -> bool:
        return session.institution_id == UUID(current_user.institution_id) and (
            str(session.author_id) == current_user.id
            or current_user.role.strip().upper() == "ADMIN"
        )

    @router.post(
        "/uploads/init", response_model=UploadInitResponse, status_code=status.HTTP_201_CREATED
    )
    async def init_upload(
        payload: UploadInitRequest,
        current_user: UserModel = Depends(get_current_user),
        quotas: QuotaService = Depends(get_quota_service),
    ) -> UploadInitResponse:
        try:
            request = UploadRequest.create(**payload.model_dump())
        except MediaValidationError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
            ) from error
        with session_factory() as db:
            quotas.ensure_available(
                db,
                current_user.institution_id,
                UsageMetric.STORAGE_BYTES,
                requested=request.size_bytes,
            )
        try:
            institution_id = UUID(current_user.institution_id)
            session = upload_service.start(institution_id, request, UUID(current_user.id))
        except MediaValidationError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
            ) from error
        with session_factory() as db:
            db.add(
                MediaModel(
                    id=str(session.media_id),
                    institution_id=str(session.institution_id),
                    author_id=current_user.id,
                    original_filename=request.filename,
                    content_type=request.content_type,
                    size_bytes=request.size_bytes,
                    declared_duration_seconds=request.duration_seconds,
                    storage_bucket=upload_service.bucket,
                    storage_key=session.key,
                    multipart_upload_id=session.upload_id,
                    status=session.status,
                )
            )
            db.commit()
        return UploadInitResponse(
            media_id=session.media_id,
            upload_id=session.upload_id,
            part_size=50 * 1024 * 1024,
            total_parts=request.total_parts,
            status=session.status,
        )

    @router.post("/{media_id}/uploads/presign-parts", response_model=PresignPartsResponse)
    async def presign_parts(
        media_id: UUID,
        payload: PresignPartsRequest,
        current_user: UserModel = Depends(get_current_user),
    ) -> PresignPartsResponse:
        session = upload_service.find(media_id)
        if session is None or session.institution_id != UUID(current_user.institution_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Upload não encontrado"
            )
        if not can_manage_upload(session, current_user):
            raise forbidden()
        if any(part < 1 or part > session.request.total_parts for part in payload.part_numbers):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Parte inválida"
            )
        return PresignPartsResponse(
            parts=upload_service.presign_parts(media_id, payload.part_numbers)
        )

    @router.post("/{media_id}/uploads/complete", response_model=UploadStatusResponse)
    async def complete_upload(
        media_id: UUID,
        payload: CompleteUploadRequest,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
        quotas: QuotaService = Depends(get_quota_service),
    ) -> UploadStatusResponse:
        session = upload_service.find(media_id)
        if session is None or session.institution_id != UUID(current_user.institution_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Upload não encontrado"
            )
        if not can_manage_upload(session, current_user):
            raise forbidden()
        try:
            completed = upload_service.complete(
                media_id,
                [part.model_dump() for part in payload.parts],
            )
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
            ) from error
        alerts: list[QuotaAlert] = []
        with session_factory() as db:
            media = db.get(MediaModel, str(media_id))
            if media is not None:
                media.status = completed.status
                # O objeto já está no storage: o upload conta como concluído mesmo que a
                # validação de metadados falhe depois (essa falha fica no status da mídia).
                db.add(media_audit_event(AuditAction.MEDIA_UPLOADED, media, current_user, request))
                alerts = quotas.record_media_stored(
                    db, media.institution_id, media.id, media.size_bytes
                )
                db.commit()
        await notify_quota_alerts(quotas, alerts)
        try:
            upload_service.enqueue_validation(media_id)
        except MetadataEnqueueError as error:
            with session_factory() as db:
                media = db.get(MediaModel, str(media_id))
                if media is not None:
                    media.status = "FAILED"
                    media.validation_error = str(error)
                    db.commit()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(error),
            ) from error
        return UploadStatusResponse(media_id=media_id, status=completed.status)

    @router.get("", response_model=MediaListResponse)
    async def list_media(
        current_user: UserModel = Depends(get_current_user),
        status_filter: str | None = None,
        content_type: str | None = None,
        search: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> MediaListResponse:
        institution_id = UUID(current_user.institution_id)
        with session_factory() as db:
            stmt = select(MediaModel).where(MediaModel.institution_id == str(institution_id))
            if status_filter:
                stmt = stmt.where(MediaModel.status == status_filter)
            if content_type:
                stmt = stmt.where(MediaModel.content_type.startswith(content_type))
            if search:
                stmt = stmt.where(MediaModel.original_filename.ilike(f"%{search}%"))
            all_media = list(db.scalars(stmt).all())
            visible = [
                media
                for media in all_media
                if can_access_media(
                    db,
                    media,
                    institution_id,
                    current_user.id,
                    current_user.role,
                )
            ]
            paged = visible[offset : offset + limit]
            latest = latest_transcript_ids(db, str(institution_id), (media.id for media in paged))
            return MediaListResponse(
                items=[
                    MediaResponse.model_validate(media).model_copy(
                        update={"latest_transcript_id": _optional_uuid(latest.get(media.id))}
                    )
                    for media in paged
                ],
                total=len(visible),
            )

    @router.post(
        "/{media_id}/shares", response_model=MediaShareResponse, status_code=status.HTTP_201_CREATED
    )
    async def share_media(
        media_id: UUID,
        payload: MediaShareRequest,
        current_user: UserModel = Depends(get_current_user),
    ) -> MediaShareResponse:
        with session_factory() as db:
            media = db.get(MediaModel, str(media_id))
            if media is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Mídia não encontrada"
                )
            if not can_manage(media, current_user):
                raise forbidden()
            shared_user = db.get(UserModel, str(payload.user_id))
            if shared_user is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado"
                )
            if shared_user.institution_id != current_user.institution_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN, detail="Usuário de outra instituição"
                )
            existing = db.scalar(
                select(MediaShareModel).where(
                    MediaShareModel.media_id == media.id,
                    MediaShareModel.user_id == shared_user.id,
                )
            )
            if existing is None:
                db.add(
                    MediaShareModel(
                        media_id=media.id,
                        user_id=shared_user.id,
                    )
                )
                db.commit()
            return MediaShareResponse(media_id=media_id, user_id=UUID(shared_user.id))

    @router.delete("/{media_id}/shares/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def unshare_media(
        media_id: UUID,
        user_id: UUID,
        current_user: UserModel = Depends(get_current_user),
    ) -> None:
        with session_factory() as db:
            media = db.get(MediaModel, str(media_id))
            if media is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Mídia não encontrada"
                )
            if not can_manage(media, current_user):
                raise forbidden()
            db.query(MediaShareModel).filter(
                MediaShareModel.media_id == media.id,
                MediaShareModel.user_id == str(user_id),
            ).delete()
            db.commit()

    @router.get("/{media_id}", response_model=MediaDetailResponse)
    async def get_media(
        media_id: UUID,
        current_user: UserModel = Depends(get_current_user),
    ) -> MediaDetailResponse:
        institution_id = UUID(current_user.institution_id)
        with session_factory() as db:
            media = db.get(MediaModel, str(media_id))
            if media is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Mídia não encontrada"
                )
            if not can_access_media(
                db,
                media,
                institution_id,
                current_user.id,
                current_user.role,
            ):
                raise forbidden()
            expires_in = 900
            preview_url = None
            download_url = None
            if media.status != "FAILED":
                try:
                    preview_url = upload_service.storage.presign_object(
                        bucket=media.storage_bucket,
                        key=media.storage_key,
                        expires_seconds=expires_in,
                    )
                    download_url = upload_service.storage.presign_object(
                        bucket=media.storage_bucket,
                        key=media.storage_key,
                        expires_seconds=expires_in,
                        download_filename=media.original_filename,
                    )
                except (StorageError, NotImplementedError) as error:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="Storage temporariamente indisponível",
                    ) from error
            latest = latest_transcript_ids(db, media.institution_id, [media.id])
            return MediaDetailResponse(
                id=UUID(media.id),
                institution_id=UUID(media.institution_id),
                author_id=UUID(media.author_id) if media.author_id else None,
                original_filename=media.original_filename,
                content_type=media.content_type,
                size_bytes=media.size_bytes,
                declared_duration_seconds=media.declared_duration_seconds,
                duration_seconds=media.duration_seconds,
                audio_codec=media.audio_codec,
                video_codec=media.video_codec,
                width=media.width,
                height=media.height,
                has_audio=media.has_audio,
                validation_error=media.validation_error,
                status=media.status,
                created_at=media.created_at,
                latest_transcript_id=_optional_uuid(latest.get(media.id)),
                source_media_id=_optional_uuid(media.source_media_id),
                preview_url=preview_url,
                download_url=download_url,
                expires_in=expires_in,
            )

    @router.delete("/{media_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_media(
        media_id: UUID,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
        quotas: QuotaService = Depends(get_quota_service),
    ) -> None:
        with session_factory() as db:
            media = db.get(MediaModel, str(media_id))
            if media is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Mídia não encontrada"
                )
            if not can_manage(media, current_user):
                raise forbidden()
            prefix = f"{media.institution_id}/{media_id}/"
            try:
                upload_service.storage.delete_prefix(
                    bucket=media.storage_bucket,
                    prefix=prefix,
                )
            except (StorageError, NotImplementedError) as error:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Não foi possível excluir os arquivos da mídia",
                ) from error
            db.query(MediaShareModel).filter(MediaShareModel.media_id == media.id).delete()
            db.add(media_audit_event(AuditAction.MEDIA_DELETED, media, current_user, request))
            quotas.record_media_released(db, media.institution_id, media.id)
            db.delete(media)
            db.commit()

    @router.post("/{media_id}/uploads/abort", status_code=status.HTTP_204_NO_CONTENT)
    async def abort_upload(
        media_id: UUID,
        current_user: UserModel = Depends(get_current_user),
    ) -> None:
        session = upload_service.find(media_id)
        if session is None or session.institution_id != UUID(current_user.institution_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Upload não encontrado"
            )
        if not can_manage_upload(session, current_user):
            raise forbidden()
        upload_service.abort(media_id)
        with session_factory() as db:
            media = db.get(MediaModel, str(media_id))
            if media is not None:
                media.status = "CANCELED"
                db.commit()

    return router
