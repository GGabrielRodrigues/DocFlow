from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from docflow.infra.database.models import MediaModel, MediaShareModel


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
