from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import ColumnElement, exists, false, or_, select, true
from sqlalchemy.orm import Session

from docflow.infra.database.models import MediaModel, MediaShareModel, TranscriptModel


def can_access_media(
    db: Session,
    media: MediaModel,
    institution_id: UUID,
    user_id: str | None,
    user_role: str | None,
) -> bool:
    if media.institution_id != str(institution_id):
        return False
    if user_role and user_role.upper() == "ADMIN":
        return True
    if user_id and media.author_id == user_id:
        return True
    if user_id:
        share = db.scalar(
            select(MediaShareModel).where(
                MediaShareModel.media_id == media.id,
                MediaShareModel.user_id == user_id,
            )
        )
        return share is not None
    return False


def accessible_media_condition(
    user_id: str | None,
    user_role: str | None,
) -> ColumnElement[bool]:
    """Equivalente SQL de `can_access_media`, sem o filtro de instituição.

    Administradores veem todas as mídias; os demais, as próprias e as
    compartilhadas com eles.
    """
    if user_role and user_role.upper() == "ADMIN":
        return true()
    if not user_id:
        return false()
    return or_(
        MediaModel.author_id == user_id,
        exists().where(
            MediaShareModel.media_id == MediaModel.id,
            MediaShareModel.user_id == user_id,
        ),
    )


def latest_transcript_ids(
    db: Session,
    institution_id: str,
    media_ids: Iterable[str],
) -> dict[str, str]:
    """Transcrição mais recente de cada mídia (por `created_at`)."""
    ids = list(dict.fromkeys(media_ids))
    if not ids:
        return {}
    rows = db.execute(
        select(TranscriptModel.media_id, TranscriptModel.id)
        .where(
            TranscriptModel.institution_id == institution_id,
            TranscriptModel.media_id.in_(ids),
        )
        .order_by(TranscriptModel.created_at.desc(), TranscriptModel.id.desc())
    ).all()
    latest: dict[str, str] = {}
    for media_id, transcript_id in rows:
        latest.setdefault(media_id, transcript_id)
    return latest
