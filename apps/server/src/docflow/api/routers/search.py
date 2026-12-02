from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.application.search import SEARCH_TYPES, SearchService, SearchType
from docflow.infra.database.models import UserModel


class SearchResultItem(BaseModel):
    type: Literal["document", "media", "transcript"]
    id: UUID
    title: str
    snippet: str | None = None
    status: str | None = None
    media_id: UUID | None = None
    segment_start_ms: int | None = None
    updated_at: datetime


class SearchCounts(BaseModel):
    document: int
    media: int
    transcript: int


class SearchResponse(BaseModel):
    items: list[SearchResultItem]
    total: int
    page: int
    page_size: int
    total_pages: int
    counts: SearchCounts


def set_tenant_context(db: Session, institution_id: str) -> None:
    # RLS do Postgres (`app.current_institution_id`), válido só nesta transação.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.current_institution_id', :institution_id, true)"),
            {"institution_id": institution_id},
        )


def _parse_types(raw: str | None) -> list[SearchType]:
    if raw is None or not raw.strip():
        return list(SEARCH_TYPES)
    requested = [item.strip().lower() for item in raw.split(",") if item.strip()]
    invalid = sorted(set(requested) - set(SEARCH_TYPES))
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Tipo de busca inválido: {', '.join(invalid)}. Use document, media ou transcript."
            ),
        )
    return [item for item in SEARCH_TYPES if item in requested]


def create_search_router(session_factory: sessionmaker[Session]) -> APIRouter:
    router = APIRouter(tags=["search"])

    @router.get(
        "/search",
        response_model=SearchResponse,
        summary="Busca global em documentos, mídias e transcrições",
    )
    def search(
        q: str = Query(
            min_length=1,
            max_length=200,
            description="Termos da busca; cada termo casa por prefixo",
        ),
        types: str | None = Query(
            default=None,
            description="Tipos separados por vírgula: document, media, transcript (padrão: todos)",
        ),
        page: int = Query(default=1, ge=1, le=50),
        page_size: int = Query(default=20, ge=1, le=50),
        current_user: UserModel = Depends(get_current_user),
    ) -> SearchResponse:
        requested_types = _parse_types(types)
        with session_factory() as db:
            set_tenant_context(db, current_user.institution_id)
            result = SearchService(db, current_user).search(q, requested_types, page, page_size)
        return SearchResponse(
            items=[
                SearchResultItem(
                    type=hit.type,
                    id=UUID(hit.id),
                    title=hit.title,
                    snippet=hit.snippet,
                    status=hit.status,
                    media_id=UUID(hit.media_id) if hit.media_id else None,
                    segment_start_ms=hit.segment_start_ms,
                    updated_at=hit.updated_at,
                )
                for hit in result.items
            ],
            total=result.total,
            page=result.page,
            page_size=result.page_size,
            total_pages=result.total_pages,
            counts=SearchCounts(**result.counts),
        )

    return router
