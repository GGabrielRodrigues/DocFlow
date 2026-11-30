from __future__ import annotations

from datetime import datetime
from math import ceil
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.infra.database.models import (
    AuditLogModel,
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


class TranscriptSegmentsResponse(BaseModel):
    transcript: TranscriptResponse
    items: list[SegmentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class SegmentEditRequest(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=10000)
    speaker_id: UUID | None = None

    @model_validator(mode="after")
    def require_edit(self) -> SegmentEditRequest:
        if not self.model_fields_set:
            raise ValueError("Informe o texto e/ou o falante a atualizar")
        if "text" in self.model_fields_set and self.text is None:
            raise ValueError("O texto do segmento não pode ser nulo")
        return self


class RenameSpeakerRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class MergeSpeakersRequest(BaseModel):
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


def create_transcripts_router(session_factory: sessionmaker[Session]) -> APIRouter:
    router = APIRouter(prefix="/transcripts", tags=["transcripts"])

    def get_transcript(
        db: Session,
        transcript_id: UUID,
        institution_id: str,
    ) -> TranscriptModel:
        transcript = db.scalar(
            select(TranscriptModel)
            .where(
                TranscriptModel.id == str(transcript_id),
                TranscriptModel.institution_id == institution_id,
            )
            .with_for_update()
        )
        if transcript is None:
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

    @router.get("/{transcript_id}", response_model=TranscriptResponse)
    def get_transcript_endpoint(
        transcript_id: UUID,
        current_user: UserModel = Depends(get_current_user),
    ) -> TranscriptResponse:
        with session_factory() as db:
            transcript = get_transcript(db, transcript_id, current_user.institution_id)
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
            transcript = get_transcript(db, transcript_id, current_user.institution_id)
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
            transcript = get_transcript(db, transcript_id, current_user.institution_id)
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
            transcript = get_transcript(db, transcript_id, current_user.institution_id)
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
            transcript = get_transcript(db, transcript_id, current_user.institution_id)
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

    @router.get("/{transcript_id}/edits", response_model=TranscriptEditsResponse)
    def list_edits(
        transcript_id: UUID,
        current_user: UserModel = Depends(get_current_user),
        limit: int = Query(default=100, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> TranscriptEditsResponse:
        with session_factory() as db:
            transcript = get_transcript(db, transcript_id, current_user.institution_id)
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
