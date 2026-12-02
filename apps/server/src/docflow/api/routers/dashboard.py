from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.api.routers.search import set_tenant_context
from docflow.application.dashboard import DashboardService
from docflow.infra.database.models import UserModel


class DashboardDocumentsByStatus(BaseModel):
    DRAFT: int
    IN_VALIDATION: int
    APPROVED: int
    RETURNED: int


class DashboardProcessingJob(BaseModel):
    id: UUID
    type: str
    state: str
    progress_percent: int
    resource_type: str
    resource_id: UUID
    resource_name: str | None = None
    created_at: datetime


class DashboardActivity(BaseModel):
    id: UUID
    action: str
    resource_type: str
    resource_id: str | None = None
    user_id: UUID | None = None
    user_name: str | None = None
    details: dict[str, Any]
    created_at: datetime


class DashboardSummaryResponse(BaseModel):
    documents_by_status: DashboardDocumentsByStatus
    documents_total: int
    media_by_status: dict[str, int]
    media_total: int
    media_processing: int
    jobs_in_progress: int
    processing_jobs: list[DashboardProcessingJob]
    recent_activity: list[DashboardActivity]
    activity_scope: Literal["institution", "user"]


def create_dashboard_router(session_factory: sessionmaker[Session]) -> APIRouter:
    router = APIRouter(prefix="/dashboard", tags=["dashboard"])

    @router.get(
        "/summary",
        response_model=DashboardSummaryResponse,
        summary="Indicadores do painel da instituição",
    )
    def dashboard_summary(
        current_user: UserModel = Depends(get_current_user),
    ) -> DashboardSummaryResponse:
        with session_factory() as db:
            set_tenant_context(db, current_user.institution_id)
            summary = DashboardService(db, current_user).summary()
        return DashboardSummaryResponse(
            documents_by_status=DashboardDocumentsByStatus(**summary.documents_by_status),
            documents_total=summary.documents_total,
            media_by_status=summary.media_by_status,
            media_total=summary.media_total,
            media_processing=summary.media_processing,
            jobs_in_progress=summary.jobs_in_progress,
            processing_jobs=[
                DashboardProcessingJob(
                    id=UUID(job.id),
                    type=job.type,
                    state=job.state,
                    progress_percent=job.progress,
                    resource_type=job.resource_type,
                    resource_id=UUID(job.resource_id),
                    resource_name=job.resource_name,
                    created_at=job.created_at,
                )
                for job in summary.processing_jobs
            ],
            recent_activity=[
                DashboardActivity(
                    id=UUID(item.id),
                    action=item.action,
                    resource_type=item.resource_type,
                    resource_id=item.resource_id,
                    user_id=UUID(item.user_id) if item.user_id else None,
                    user_name=item.user_name,
                    details=item.details,
                    created_at=item.created_at,
                )
                for item in summary.recent_activity
            ],
            activity_scope="institution" if summary.activity_scope == "institution" else "user",
        )

    return router
