from __future__ import annotations

from datetime import datetime
from io import BytesIO
from math import ceil
from typing import Literal
from uuid import UUID, uuid4

from celery import Celery
from docx import Document
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.quotas import get_quota_service
from docflow.api.routers.auth import get_current_user
from docflow.api.routers.jobs import JobResponse, job_response
from docflow.api.schemas import APIRequestModel
from docflow.application.ai_consent import (
    AIProcessingDisabledError,
    ensure_ai_processing_enabled,
)
from docflow.application.media_access import accessible_media_condition, can_access_media
from docflow.application.usage import QuotaService, media_transcription_seconds
from docflow.domain.jobs import JobState, JobType
from docflow.domain.usage import UsageMetric
from docflow.infra.database.models import (
    AuditLogModel,
    JobModel,
    MediaModel,
    SpeakerModel,
    TranscriptEditModel,
    TranscriptModel,
    TranscriptSegmentModel,
    UserModel,
)


class SpeakerResponse(BaseModel):
    id: UUID
    name: str

    model_config = ConfigDict(from_attributes=True)


class SegmentResponse(BaseModel):
    id: UUID
    transcript_id: UUID
    speaker_id: UUID | None
    speaker: SpeakerResponse | None
    start_ms: int
    end_ms: int
    text: str
    confidence: float | None


class TranscriptResponse(BaseModel):
    id: UUID
    media_id: UUID
    language: str
    version: int
    speakers: list[SpeakerResponse]


class TranscriptSummaryResponse(BaseModel):
    id: UUID
    media_id: UUID
    media_filename: str
    language: str
    version: int
    speakers_count: int
    segments_count: int
    created_at: datetime
    updated_at: datetime


class PaginatedTranscriptsResponse(BaseModel):
    items: list[TranscriptSummaryResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class TranscriptSegmentsResponse(BaseModel):
    transcript: TranscriptResponse
    items: list[SegmentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class SegmentEditRequest(APIRequestModel):
    text: str | None = Field(default=None, min_length=1, max_length=10000)
    speaker_id: UUID | None = None

    @model_validator(mode="after")
    def require_edit(self) -> SegmentEditRequest:
        if not self.model_fields_set:
            raise ValueError("Informe o texto e/ou o falante a atualizar")
        if "text" in self.model_fields_set and self.text is None:
            raise ValueError("O texto do segmento não pode ser nulo")
        return self


class RenameSpeakerRequest(APIRequestModel):
    name: str = Field(min_length=1, max_length=120)


class MergeSpeakersRequest(APIRequestModel):
    target_speaker_id: UUID


class TranscriptEditResponse(BaseModel):
    id: UUID
    transcript_id: UUID
    editor_id: UUID
    version: int
    action: str
    details: dict[str, object]
    created_at: datetime


class TranscriptEditsResponse(BaseModel):
    transcript_id: UUID
    current_version: int
    items: list[TranscriptEditResponse]
    total: int


class TranscriptionRequest(APIRequestModel):
    language: str = Field(default="pt-BR", min_length=2, max_length=20)
    expected_speakers: int | None = Field(default=None, ge=1)


def _format_timestamp(milliseconds: int, separator: str = ".") -> str:
    total_seconds, millis = divmod(milliseconds, 1000)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}{separator}{millis:03}"


def _speaker_label(segment: TranscriptSegmentModel, speaker_names: dict[str, str]) -> str:
    if segment.speaker_id is None:
        return ""
    name = speaker_names.get(segment.speaker_id)
    return f"{name}: " if name else ""


def create_transcripts_router(session_factory: sessionmaker[Session]) -> APIRouter:
    router = APIRouter(prefix="/transcripts", tags=["transcripts"])

    def get_transcript(
        db: Session,
        transcript_id: UUID,
        user: UserModel,
    ) -> TranscriptModel:
        transcript = db.scalar(
            select(TranscriptModel)
            .where(
                TranscriptModel.id == str(transcript_id),
                TranscriptModel.institution_id == user.institution_id,
            )
            .with_for_update()
        )
        # A transcrição herda o acesso da mídia (autor, administradores e compartilhados):
        # sem isso, um funcionário abria pelo id a transcrição de uma mídia não compartilhada.
        media = db.get(MediaModel, transcript.media_id) if transcript is not None else None
        if (
            transcript is None
            or media is None
            or not can_access_media(
                db, media, UUID(user.institution_id), user.id, user.role
            )
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Transcrição não encontrada",
            )
        return transcript

    def get_speaker(
        db: Session,
        transcript_id: str,
        speaker_id: UUID,
        institution_id: str,
    ) -> SpeakerModel:
        speaker = db.scalar(
            select(SpeakerModel).where(
                SpeakerModel.id == str(speaker_id),
                SpeakerModel.transcript_id == transcript_id,
                SpeakerModel.institution_id == institution_id,
            )
        )
        if speaker is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Falante não encontrado nesta transcrição",
            )
        if speaker.merged_into_id is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="O falante já foi mesclado",
            )
        return speaker

    def record_edit(
        db: Session,
        transcript: TranscriptModel,
        user: UserModel,
        *,
        action: str,
        details: dict[str, object],
        request: Request,
    ) -> None:
        transcript.version += 1
        edit_id = str(uuid4())
        db.add(
            TranscriptEditModel(
                id=edit_id,
                institution_id=transcript.institution_id,
                transcript_id=transcript.id,
                editor_id=user.id,
                version=transcript.version,
                action=action,
                details=details,
            )
        )
        db.add(
            AuditLogModel(
                institution_id=transcript.institution_id,
                user_id=user.id,
                action=action,
                resource_type="transcript",
                resource_id=transcript.id,
                details={
                    "transcript_version": transcript.version,
                    "edit_id": edit_id,
                    **details,
                },
                ip_address=request.client.host if request.client else None,
            )
        )
        db.flush()

    def segment_response(db: Session, segment: TranscriptSegmentModel) -> SegmentResponse:
        speaker = db.get(SpeakerModel, segment.speaker_id) if segment.speaker_id else None
        return SegmentResponse(
            id=UUID(segment.id),
            transcript_id=UUID(segment.transcript_id),
            speaker_id=UUID(segment.speaker_id) if segment.speaker_id else None,
            speaker=(
                SpeakerResponse(id=UUID(speaker.id), name=speaker.name)
                if speaker is not None and speaker.merged_into_id is None
                else None
            ),
            start_ms=segment.start_ms,
            end_ms=segment.end_ms,
            text=segment.text,
            confidence=segment.confidence,
        )

    @router.get(
        "",
        response_model=PaginatedTranscriptsResponse,
        summary="Lista transcrições acessíveis (paginado, filtro por mídia)",
    )
    def list_transcripts(
        current_user: UserModel = Depends(get_current_user),
        media_id: UUID | None = Query(default=None),
        search: str | None = Query(
            default=None,
            max_length=255,
            description="Busca pelo nome do arquivo da mídia",
        ),
        sort_by: Literal["created_at", "updated_at"] = Query(default="created_at"),
        sort_order: Literal["asc", "desc"] = Query(default="desc"),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ) -> PaginatedTranscriptsResponse:
        institution_id = current_user.institution_id
        with session_factory() as db:
            if media_id is not None:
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

            statement = (
                select(TranscriptModel, MediaModel.original_filename)
                .join(MediaModel, MediaModel.id == TranscriptModel.media_id)
                .where(
                    TranscriptModel.institution_id == institution_id,
                    MediaModel.institution_id == institution_id,
                    accessible_media_condition(current_user.id, current_user.role),
                )
            )
            if media_id is not None:
                statement = statement.where(TranscriptModel.media_id == str(media_id))
            if search:
                statement = statement.where(MediaModel.original_filename.ilike(f"%{search}%"))
            total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
            sort_column = (
                TranscriptModel.updated_at
                if sort_by == "updated_at"
                else TranscriptModel.created_at
            )
            ordering = (
                (sort_column.desc(), TranscriptModel.id.desc())
                if sort_order == "desc"
                else (sort_column.asc(), TranscriptModel.id.asc())
            )
            rows = db.execute(
                statement.order_by(*ordering).offset((page - 1) * page_size).limit(page_size)
            ).all()
            transcript_ids = [transcript.id for transcript, _ in rows]
            speakers_count: dict[str, int] = {}
            segments_count: dict[str, int] = {}
            if transcript_ids:
                speakers_count = {
                    transcript_id: count
                    for transcript_id, count in db.execute(
                        select(SpeakerModel.transcript_id, func.count())
                        .where(
                            SpeakerModel.transcript_id.in_(transcript_ids),
                            SpeakerModel.institution_id == institution_id,
                            SpeakerModel.merged_into_id.is_(None),
                        )
                        .group_by(SpeakerModel.transcript_id)
                    ).all()
                }
                segments_count = {
                    transcript_id: count
                    for transcript_id, count in db.execute(
                        select(TranscriptSegmentModel.transcript_id, func.count())
                        .where(
                            TranscriptSegmentModel.transcript_id.in_(transcript_ids),
                            TranscriptSegmentModel.institution_id == institution_id,
                        )
                        .group_by(TranscriptSegmentModel.transcript_id)
                    ).all()
                }
            return PaginatedTranscriptsResponse(
                items=[
                    TranscriptSummaryResponse(
                        id=UUID(transcript.id),
                        media_id=UUID(transcript.media_id),
                        media_filename=filename,
                        language=transcript.language,
                        version=transcript.version,
                        speakers_count=speakers_count.get(transcript.id, 0),
                        segments_count=segments_count.get(transcript.id, 0),
                        created_at=transcript.created_at,
                        updated_at=transcript.updated_at,
                    )
                    for transcript, filename in rows
                ],
                total=total,
                page=page,
                page_size=page_size,
                total_pages=ceil(total / page_size) if total else 0,
            )

    @router.get("/{transcript_id}", response_model=TranscriptResponse)
    def get_transcript_endpoint(
        transcript_id: UUID,
        current_user: UserModel = Depends(get_current_user),
    ) -> TranscriptResponse:
        with session_factory() as db:
            transcript = get_transcript(db, transcript_id, current_user)
            speakers = list(
                db.scalars(
                    select(SpeakerModel)
                    .where(
                        SpeakerModel.transcript_id == transcript.id,
                        SpeakerModel.institution_id == current_user.institution_id,
                        SpeakerModel.merged_into_id.is_(None),
                    )
                    .order_by(SpeakerModel.created_at, SpeakerModel.id)
                ).all()
            )
            return TranscriptResponse(
                id=UUID(transcript.id),
                media_id=UUID(transcript.media_id),
                language=transcript.language,
                version=transcript.version,
                speakers=[
                    SpeakerResponse(id=UUID(speaker.id), name=speaker.name)
                    for speaker in speakers
                ],
            )

    @router.get("/{transcript_id}/segments", response_model=TranscriptSegmentsResponse)
    def list_segments(
        transcript_id: UUID,
        current_user: UserModel = Depends(get_current_user),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=50, ge=1, le=200),
    ) -> TranscriptSegmentsResponse:
        with session_factory() as db:
            transcript = get_transcript(db, transcript_id, current_user)
            statement = select(TranscriptSegmentModel).where(
                TranscriptSegmentModel.transcript_id == transcript.id,
                TranscriptSegmentModel.institution_id == current_user.institution_id,
            )
            total = db.scalar(
                select(func.count()).select_from(statement.subquery())
            ) or 0
            segments = list(
                db.scalars(
                    statement.order_by(
                        TranscriptSegmentModel.start_ms,
                        TranscriptSegmentModel.id,
                    )
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                ).all()
            )
            return TranscriptSegmentsResponse(
                transcript=TranscriptResponse(
                    id=UUID(transcript.id),
                    media_id=UUID(transcript.media_id),
                    language=transcript.language,
                    version=transcript.version,
                    speakers=[
                        SpeakerResponse(id=UUID(speaker.id), name=speaker.name)
                        for speaker in db.scalars(
                            select(SpeakerModel)
                            .where(
                                SpeakerModel.transcript_id == transcript.id,
                                SpeakerModel.institution_id == current_user.institution_id,
                                SpeakerModel.merged_into_id.is_(None),
                            )
                            .order_by(SpeakerModel.created_at, SpeakerModel.id)
                        ).all()
                    ],
                ),
                items=[segment_response(db, segment) for segment in segments],
                total=total,
                page=page,
                page_size=page_size,
                total_pages=ceil(total / page_size) if total else 0,
            )

    @router.get(
        "/{transcript_id}/segments/{segment_id}",
        response_model=SegmentResponse,
    )
    def get_segment(
        transcript_id: UUID,
        segment_id: UUID,
        current_user: UserModel = Depends(get_current_user),
    ) -> SegmentResponse:
        with session_factory() as db:
            transcript = get_transcript(db, transcript_id, current_user)
            segment = db.scalar(
                select(TranscriptSegmentModel).where(
                    TranscriptSegmentModel.id == str(segment_id),
                    TranscriptSegmentModel.transcript_id == transcript.id,
                    TranscriptSegmentModel.institution_id == current_user.institution_id,
                )
            )
            if segment is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Trecho não encontrado nesta transcrição",
                )
            return segment_response(db, segment)

    @router.patch(
        "/{transcript_id}/segments/{segment_id}",
        response_model=SegmentResponse,
    )
    def edit_segment(
        transcript_id: UUID,
        segment_id: UUID,
        payload: SegmentEditRequest,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
    ) -> SegmentResponse:
        with session_factory() as db:
            transcript = get_transcript(db, transcript_id, current_user)
            segment = db.scalar(
                select(TranscriptSegmentModel).where(
                    TranscriptSegmentModel.id == str(segment_id),
                    TranscriptSegmentModel.transcript_id == transcript.id,
                    TranscriptSegmentModel.institution_id == current_user.institution_id,
                )
            )
            if segment is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Trecho não encontrado nesta transcrição",
                )
            details: dict[str, object] = {"segment_id": segment.id, "changes": {}}
            changes: dict[str, object] = {}
            details["changes"] = changes
            if "text" in payload.model_fields_set:
                new_text = str(payload.text).strip()
                if not new_text:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail="O texto do segmento não pode ficar vazio",
                    )
                changes["text"] = {"from": segment.text, "to": new_text}
                segment.text = new_text
            if "speaker_id" in payload.model_fields_set:
                previous = segment.speaker_id
                if payload.speaker_id is not None:
                    speaker = get_speaker(
                        db,
                        transcript.id,
                        payload.speaker_id,
                        current_user.institution_id,
                    )
                    segment.speaker_id = speaker.id
                else:
                    segment.speaker_id = None
                changes["speaker_id"] = {"from": previous, "to": segment.speaker_id}
            record_edit(
                db,
                transcript,
                current_user,
                action="transcript.segment_updated",
                details=details,
                request=request,
            )
            db.commit()
            db.refresh(segment)
            return segment_response(db, segment)

    @router.patch(
        "/{transcript_id}/speakers/{speaker_id}",
        response_model=SpeakerResponse,
    )
    def rename_speaker(
        transcript_id: UUID,
        speaker_id: UUID,
        payload: RenameSpeakerRequest,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
    ) -> SpeakerResponse:
        new_name = payload.name.strip()
        if not new_name:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="O nome do falante não pode ficar vazio",
            )
        with session_factory() as db:
            transcript = get_transcript(db, transcript_id, current_user)
            speaker = get_speaker(
                db,
                transcript.id,
                speaker_id,
                current_user.institution_id,
            )
            previous_name = speaker.name
            speaker.name = new_name
            record_edit(
                db,
                transcript,
                current_user,
                action="transcript.speaker_renamed",
                details={
                    "speaker_id": speaker.id,
                    "name": {"from": previous_name, "to": new_name},
                },
                request=request,
            )
            db.commit()
            db.refresh(speaker)
            return SpeakerResponse(id=UUID(speaker.id), name=speaker.name)

    @router.post(
        "/{transcript_id}/speakers/{speaker_id}/merge",
        response_model=SpeakerResponse,
    )
    def merge_speakers(
        transcript_id: UUID,
        speaker_id: UUID,
        payload: MergeSpeakersRequest,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
    ) -> SpeakerResponse:
        if speaker_id == payload.target_speaker_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Selecione dois falantes diferentes",
            )
        with session_factory() as db:
            transcript = get_transcript(db, transcript_id, current_user)
            source = get_speaker(
                db,
                transcript.id,
                speaker_id,
                current_user.institution_id,
            )
            target = get_speaker(
                db,
                transcript.id,
                payload.target_speaker_id,
                current_user.institution_id,
            )
            segment_ids = list(
                db.scalars(
                    select(TranscriptSegmentModel.id).where(
                        TranscriptSegmentModel.transcript_id == transcript.id,
                        TranscriptSegmentModel.institution_id == current_user.institution_id,
                        TranscriptSegmentModel.speaker_id == source.id,
                    )
                ).all()
            )
            db.execute(
                update(TranscriptSegmentModel)
                .where(
                    TranscriptSegmentModel.transcript_id == transcript.id,
                    TranscriptSegmentModel.institution_id == current_user.institution_id,
                    TranscriptSegmentModel.speaker_id == source.id,
                )
                .values(speaker_id=target.id)
            )
            source.merged_into_id = target.id
            record_edit(
                db,
                transcript,
                current_user,
                action="transcript.speakers_merged",
                details={
                    "source_speaker_id": source.id,
                    "target_speaker_id": target.id,
                    "segment_ids": segment_ids,
                },
                request=request,
            )
            db.commit()
            db.refresh(target)
            return SpeakerResponse(id=UUID(target.id), name=target.name)

    @router.get("/{transcript_id}/export")
    def export_transcript(
        transcript_id: UUID,
        current_user: UserModel = Depends(get_current_user),
        format_: Literal["txt", "docx", "srt", "vtt"] = Query(alias="format"),
    ) -> Response:
        with session_factory() as db:
            transcript = get_transcript(db, transcript_id, current_user)
            segments = list(
                db.scalars(
                    select(TranscriptSegmentModel)
                    .where(
                        TranscriptSegmentModel.transcript_id == transcript.id,
                        TranscriptSegmentModel.institution_id == current_user.institution_id,
                    )
                    .order_by(
                        TranscriptSegmentModel.start_ms,
                        TranscriptSegmentModel.id,
                    )
                ).all()
            )
            speakers = db.scalars(
                select(SpeakerModel).where(
                    SpeakerModel.transcript_id == transcript.id,
                    SpeakerModel.institution_id == current_user.institution_id,
                    SpeakerModel.merged_into_id.is_(None),
                )
            ).all()
            speaker_names = {speaker.id: speaker.name for speaker in speakers}

            if format_ == "txt":
                lines = [f"Transcrição ({transcript.language})", ""]
                lines.extend(
                    f"[{_format_timestamp(segment.start_ms)} - "
                    f"{_format_timestamp(segment.end_ms)}] "
                    f"{_speaker_label(segment, speaker_names)}{segment.text}"
                    for segment in segments
                )
                content: bytes | str = "\n".join(lines)
                media_type = "text/plain; charset=utf-8"
            elif format_ in ("srt", "vtt"):
                separator = "," if format_ == "srt" else "."
                cues = [
                    f"{index}\n"
                    f"{_format_timestamp(segment.start_ms, separator)} --> "
                    f"{_format_timestamp(segment.end_ms, separator)}\n"
                    f"{_speaker_label(segment, speaker_names)}{segment.text}"
                    for index, segment in enumerate(segments, start=1)
                ]
                content = (
                    "\n\n".join(cues)
                    if format_ == "srt"
                    else "WEBVTT\n\n" + "\n\n".join(cues)
                )
                media_type = "application/x-subrip" if format_ == "srt" else "text/vtt"
            else:
                document = Document()
                document.add_heading("Transcrição", level=1)
                document.add_paragraph(f"Idioma: {transcript.language}")
                for segment in segments:
                    start = _format_timestamp(segment.start_ms)
                    end = _format_timestamp(segment.end_ms)
                    document.add_paragraph(
                        f"[{start} - {end}] "
                        f"{_speaker_label(segment, speaker_names)}{segment.text}"
                    )
                buffer = BytesIO()
                document.save(buffer)
                content = buffer.getvalue()
                media_type = (
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                )

        return Response(
            content=content,
            media_type=media_type,
            headers={
                "Content-Disposition": (
                    f'attachment; filename="transcript-{transcript_id}.{format_}"'
                )
            },
        )

    @router.get("/{transcript_id}/edits", response_model=TranscriptEditsResponse)
    def list_edits(
        transcript_id: UUID,
        current_user: UserModel = Depends(get_current_user),
        limit: int = Query(default=100, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> TranscriptEditsResponse:
        with session_factory() as db:
            transcript = get_transcript(db, transcript_id, current_user)
            statement = select(TranscriptEditModel).where(
                TranscriptEditModel.transcript_id == transcript.id,
                TranscriptEditModel.institution_id == current_user.institution_id,
            )
            total = db.scalar(
                select(func.count()).select_from(statement.subquery())
            ) or 0
            edits = list(
                db.scalars(
                    statement.order_by(TranscriptEditModel.version.desc())
                    .offset(offset)
                    .limit(limit)
                ).all()
            )
            return TranscriptEditsResponse(
                transcript_id=UUID(transcript.id),
                current_version=transcript.version,
                items=[
                    TranscriptEditResponse(
                        id=UUID(edit.id),
                        transcript_id=UUID(edit.transcript_id),
                        editor_id=UUID(edit.editor_id),
                        version=edit.version,
                        action=edit.action,
                        details=edit.details,
                        created_at=edit.created_at,
                    )
                    for edit in edits
                ],
                total=total,
            )

    return router


def create_transcription_requests_router(
    session_factory: sessionmaker[Session],
    celery_app: Celery,
) -> APIRouter:
    router = APIRouter(prefix="/media", tags=["transcripts"])

    @router.post(
        "/{media_id}/transcribe",
        response_model=JobResponse,
        status_code=status.HTTP_202_ACCEPTED,
    )
    def request_transcription(
        media_id: UUID,
        payload: TranscriptionRequest,
        current_user: UserModel = Depends(get_current_user),
        idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
        quotas: QuotaService = Depends(get_quota_service),
    ) -> JobResponse:
        institution_id = current_user.institution_id
        job_payload: dict[str, object] = {
            "language": payload.language,
            "expected_speakers": payload.expected_speakers,
        }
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
                    detail=f"Mídia indisponível para transcrição (status: {media.status})",
                )
            if media.has_audio is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Os metadados de áudio da mídia ainda não foram validados",
                )
            if media.has_audio is False:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="A mídia não contém áudio para transcrição",
                )
            try:
                # RN-15: o áudio só vai ao provedor externo com a IA em nuvem habilitada.
                ensure_ai_processing_enabled(db, institution_id)
            except AIProcessingDisabledError as error:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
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
                if existing is not None and (
                    existing.type != JobType.TRANSCRIPTION.value
                    or existing.resource_type != "MEDIA"
                    or existing.resource_id != str(media_id)
                    or existing.payload != job_payload
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Chave de idempotência já utilizada para outra solicitação",
                    )
            if existing is None:
                existing = db.scalar(
                    select(JobModel)
                    .where(
                        JobModel.institution_id == institution_id,
                        JobModel.type == JobType.TRANSCRIPTION.value,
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
                )
                if existing is not None and existing.payload != job_payload:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Já existe uma solicitação de transcrição com outros parâmetros",
                    )
            if existing is not None:
                return job_response(existing)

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
                type=JobType.TRANSCRIPTION.value,
                state=JobState.QUEUED.value,
                progress=0,
                error=None,
                attempts=1,
                resource_type="MEDIA",
                resource_id=str(media_id),
                payload=job_payload,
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
                    if (
                        existing is not None
                        and existing.type == JobType.TRANSCRIPTION.value
                        and existing.resource_type == "MEDIA"
                        and existing.resource_id == str(media_id)
                        and existing.payload == job_payload
                    ):
                        return job_response(existing)
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Não foi possível criar o job por conflito de idempotência",
                ) from conflict
            db.refresh(job)
            task = celery_app.tasks["docflow.tasks.jobs.run"]
            result = task.apply_async(args=[job.id, job.institution_id])
            job.celery_task_id = result.id
            db.commit()
            db.refresh(job)
            return job_response(job)

    return router
