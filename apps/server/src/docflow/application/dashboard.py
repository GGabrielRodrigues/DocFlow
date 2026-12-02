"""Indicadores do painel da instituição (BE-19, RF-28).

O escopo segue as regras de acesso das rotas de detalhe: o `ADMIN` vê a instituição
inteira; os demais usuários veem os próprios documentos e os que estão em validação,
as mídias acessíveis (`accessible_media_condition`), os jobs que solicitaram e a própria
atividade na trilha de auditoria (a trilha completa é exclusiva do administrador).
Consumo de cotas fica para a BE-20.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final

from sqlalchemy import ColumnElement, func, or_, select, true
from sqlalchemy.orm import Session

from docflow.application.media_access import accessible_media_condition
from docflow.domain.documents import DocumentStatus
from docflow.domain.jobs import JobState
from docflow.infra.database.models import (
    AuditLogModel,
    DocumentModel,
    JobModel,
    MediaModel,
    TranscriptModel,
    UserModel,
)

RECENT_ACTIVITY_LIMIT: Final = 10
PROCESSING_JOBS_LIMIT: Final = 10
IN_PROGRESS_JOB_STATES: Final = (JobState.QUEUED.value, JobState.PROCESSING.value)
PROCESSING_MEDIA_STATES: Final = ("UPLOADING", "PROCESSING")


@dataclass(frozen=True, slots=True)
class ProcessingJob:
    id: str
    type: str
    state: str
    progress: int
    resource_type: str
    resource_id: str
    resource_name: str | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RecentActivity:
    id: str
    action: str
    resource_type: str
    resource_id: str | None
    user_id: str | None
    user_name: str | None
    details: dict[str, Any]
    created_at: datetime


@dataclass(frozen=True, slots=True)
class DashboardSummary:
    documents_by_status: dict[str, int]
    documents_total: int
    media_by_status: dict[str, int]
    media_total: int
    media_processing: int
    jobs_in_progress: int
    processing_jobs: list[ProcessingJob]
    recent_activity: list[RecentActivity]
    activity_scope: str


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class DashboardService:
    def __init__(self, db: Session, user: UserModel) -> None:
        self._db = db
        self._user = user
        self._institution_id = user.institution_id
        self._is_admin = user.role.strip().upper() == "ADMIN"

    def summary(self) -> DashboardSummary:
        documents_by_status = self._documents_by_status()
        media_by_status = self._media_by_status()
        jobs_in_progress, processing_jobs = self._jobs()
        return DashboardSummary(
            documents_by_status=documents_by_status,
            documents_total=sum(documents_by_status.values()),
            media_by_status=media_by_status,
            media_total=sum(media_by_status.values()),
            media_processing=sum(
                media_by_status.get(state, 0) for state in PROCESSING_MEDIA_STATES
            ),
            jobs_in_progress=jobs_in_progress,
            processing_jobs=processing_jobs,
            recent_activity=self._recent_activity(),
            activity_scope="institution" if self._is_admin else "user",
        )

    def _document_visibility(self) -> ColumnElement[bool]:
        # Mesma regra de `GET /api/v1/documents/{id}`.
        if self._is_admin:
            return true()
        return or_(
            DocumentModel.author_id == self._user.id,
            DocumentModel.status == DocumentStatus.IN_VALIDATION.value,
        )

    def _documents_by_status(self) -> dict[str, int]:
        counts = dict.fromkeys((status.value for status in DocumentStatus), 0)
        rows = self._db.execute(
            select(DocumentModel.status, func.count())
            .where(
                DocumentModel.institution_id == self._institution_id,
                self._document_visibility(),
            )
            .group_by(DocumentModel.status)
        ).all()
        for status, count in rows:
            counts[status] = count
        return counts

    def _media_by_status(self) -> dict[str, int]:
        rows = self._db.execute(
            select(MediaModel.status, func.count())
            .where(
                MediaModel.institution_id == self._institution_id,
                accessible_media_condition(self._user.id, self._user.role),
            )
            .group_by(MediaModel.status)
        ).all()
        return {status: count for status, count in rows}

    def _jobs(self) -> tuple[int, list[ProcessingJob]]:
        statement = select(JobModel).where(
            JobModel.institution_id == self._institution_id,
            JobModel.state.in_(IN_PROGRESS_JOB_STATES),
        )
        if not self._is_admin:
            statement = statement.where(JobModel.requested_by_id == self._user.id)
        total = self._db.scalar(select(func.count()).select_from(statement.subquery())) or 0
        jobs = list(
            self._db.scalars(
                statement.order_by(JobModel.created_at.desc(), JobModel.id.desc()).limit(
                    PROCESSING_JOBS_LIMIT
                )
            ).all()
        )
        names = self._resource_names(jobs)
        return total, [
            ProcessingJob(
                id=job.id,
                type=job.type,
                state=job.state,
                progress=job.progress,
                resource_type=job.resource_type,
                resource_id=job.resource_id,
                resource_name=names.get((job.resource_type.lower(), job.resource_id)),
                created_at=_aware(job.created_at),
            )
            for job in jobs
        ]

    def _resource_names(self, jobs: list[JobModel]) -> dict[tuple[str, str], str]:
        """Nome legível do recurso de cada job (arquivo da mídia ou título do documento).

        Jobs gravam `resource_type` em maiúsculas (`MEDIA`, `DOCUMENT`).
        """
        ids: dict[str, set[str]] = {}
        for job in jobs:
            ids.setdefault(job.resource_type.lower(), set()).add(job.resource_id)
        names: dict[tuple[str, str], str] = {}
        if ids.get("media"):
            for media_id, filename in self._db.execute(
                select(MediaModel.id, MediaModel.original_filename).where(
                    MediaModel.institution_id == self._institution_id,
                    MediaModel.id.in_(ids["media"]),
                )
            ).all():
                names[("media", media_id)] = filename
        if ids.get("transcript"):
            for transcript_id, filename in self._db.execute(
                select(TranscriptModel.id, MediaModel.original_filename)
                .join(MediaModel, MediaModel.id == TranscriptModel.media_id)
                .where(
                    TranscriptModel.institution_id == self._institution_id,
                    TranscriptModel.id.in_(ids["transcript"]),
                )
            ).all():
                names[("transcript", transcript_id)] = filename
        if ids.get("document"):
            for document_id, title in self._db.execute(
                select(DocumentModel.id, DocumentModel.title).where(
                    DocumentModel.institution_id == self._institution_id,
                    DocumentModel.id.in_(ids["document"]),
                )
            ).all():
                names[("document", document_id)] = title
        return names

    def _recent_activity(self) -> list[RecentActivity]:
        statement = select(AuditLogModel, UserModel.name).outerjoin(
            UserModel,
            (UserModel.id == AuditLogModel.user_id)
            & (UserModel.institution_id == AuditLogModel.institution_id),
        )
        statement = statement.where(AuditLogModel.institution_id == self._institution_id)
        if not self._is_admin:
            statement = statement.where(AuditLogModel.user_id == self._user.id)
        rows = self._db.execute(
            statement.order_by(AuditLogModel.created_at.desc(), AuditLogModel.id.desc()).limit(
                RECENT_ACTIVITY_LIMIT
            )
        ).all()
        return [
            RecentActivity(
                id=log.id,
                action=log.action,
                resource_type=log.resource_type,
                resource_id=log.resource_id,
                user_id=log.user_id,
                user_name=user_name,
                details=dict(log.details or {}),
                created_at=_aware(log.created_at),
            )
            for log, user_name in rows
        ]
