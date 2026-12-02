"""Busca global de documentos, mídias e transcrições (BE-19, RF-29).

No PostgreSQL, documentos e transcrições usam busca textual (`tsvector`, configuração
`portuguese`) com prefixo em cada termo, apoiada pelos índices GIN da migração
`0015_search_index`. No SQLite (testes e desenvolvimento local) o caminho equivalente é
`LIKE` por termo. Mídias são buscadas pelo nome do arquivo com `LIKE`/`ILIKE` nos dois
bancos: o analisador de texto do Postgres não separa bem nomes de arquivo.

Regras de acesso iguais às rotas de detalhe:
- documentos: autor, `ADMIN` ou qualquer usuário da instituição se `IN_VALIDATION`
  (mesma regra de `GET /api/v1/documents/{id}`);
- mídias e transcrições: `accessible_media_condition` (equivalente SQL de
  `can_access_media`), a mesma usada por `GET /api/v1/transcripts`.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from math import ceil
from typing import Any, Final, Literal, cast, get_args

from sqlalchemy import (
    ColumnElement,
    Select,
    and_,
    exists,
    func,
    literal,
    or_,
    select,
    text,
    true,
)
from sqlalchemy.orm import Session

from docflow.application.media_access import accessible_media_condition
from docflow.domain.documents import DocumentStatus
from docflow.infra.database.models import (
    DocumentModel,
    DocumentVersionModel,
    MediaModel,
    SpeakerModel,
    TranscriptModel,
    TranscriptSegmentModel,
    UserModel,
)

SearchType = Literal["document", "media", "transcript"]
SEARCH_TYPES: Final[tuple[SearchType, ...]] = get_args(SearchType)

MAX_SEARCH_TERMS: Final = 8
SNIPPET_RADIUS: Final = 80

# Expressões indexadas na migração `0015_search_index`. O texto precisa ser idêntico ao
# do índice para o planejador do Postgres usá-lo.
DOCUMENT_VERSION_TSVECTOR_SQL: Final = (
    "(to_tsvector('portuguese'::regconfig, coalesce(document_versions.title, '')) || "
    "jsonb_to_tsvector('portuguese'::regconfig, document_versions.sections::jsonb, "
    "'[\"string\"]'))"
)
TRANSCRIPT_SEGMENT_TSVECTOR_SQL: Final = (
    "to_tsvector('portuguese'::regconfig, transcript_segments.text)"
)


def search_terms(query: str) -> list[str]:
    """Termos alfanuméricos da busca, em minúsculas (no máximo `MAX_SEARCH_TERMS`).

    Pontuação, `_` e operadores são descartados: os termos vão para `to_tsquery` e
    `LIKE` sem precisar de escape de sintaxe.
    """
    return re.findall(r"[^\W_]+", query.lower())[:MAX_SEARCH_TERMS]


def _fold(value: str) -> str:
    """Minúsculas sem acento, preservando o comprimento (para recortar trechos)."""
    return "".join(unicodedata.normalize("NFKD", char.lower())[:1] or char for char in value)


def make_snippet(content: str, terms: Sequence[str]) -> str | None:
    """Trecho de `content` ao redor da primeira ocorrência de algum termo."""
    content = " ".join(content.split())
    if not content:
        return None
    folded = _fold(content)
    positions = [index for term in terms if (index := folded.find(_fold(term))) >= 0]
    if not positions:
        return None
    start = max(0, min(positions) - SNIPPET_RADIUS)
    end = min(len(content), min(positions) + SNIPPET_RADIUS)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(content) else ""
    return f"{prefix}{content[start:end].strip()}{suffix}"


@dataclass(frozen=True, slots=True)
class SearchHit:
    type: SearchType
    id: str
    title: str
    updated_at: datetime
    snippet: str | None = None
    status: str | None = None
    media_id: str | None = None
    segment_start_ms: int | None = None


@dataclass(frozen=True, slots=True)
class SearchResult:
    items: list[SearchHit]
    total: int
    page: int
    page_size: int
    counts: dict[SearchType, int] = field(default_factory=dict)

    @property
    def total_pages(self) -> int:
        return ceil(self.total / self.page_size) if self.total else 0


def _aware(value: datetime) -> datetime:
    # O SQLite devolve datas sem fuso (e `media.created_at` é gravado sem fuso).
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class SearchService:
    def __init__(self, db: Session, user: UserModel) -> None:
        self._db = db
        self._user = user
        self._institution_id = user.institution_id
        self._is_admin = user.role.strip().upper() == "ADMIN"
        self._postgres = db.get_bind().dialect.name == "postgresql"

    # --- condições de correspondência -------------------------------------------------

    def _tsquery(self, terms: Sequence[str]) -> str:
        return " & ".join(f"{term}:*" for term in terms)

    def _like_all(self, column: Any, terms: Sequence[str]) -> ColumnElement[bool]:
        return and_(*(func.lower(column).contains(term, autoescape=True) for term in terms))

    def _document_match(self, terms: Sequence[str]) -> ColumnElement[bool]:
        if self._postgres:
            return cast(
                ColumnElement[bool],
                text(
                    f"{DOCUMENT_VERSION_TSVECTOR_SQL} @@ "
                    "to_tsquery('portuguese'::regconfig, :document_tsquery)"
                ).bindparams(document_tsquery=self._tsquery(terms)),
            )
        # SQLite: `json_each` decodifica o JSON (acentos ficam escapados no texto bruto).
        conditions = []
        for term in terms:
            section = func.json_each(DocumentVersionModel.sections).table_valued("value")
            conditions.append(
                or_(
                    func.lower(DocumentVersionModel.title).contains(term, autoescape=True),
                    exists(
                        select(literal(1))
                        .select_from(section)
                        .where(func.lower(section.c.value).contains(term, autoescape=True))
                    ),
                )
            )
        return and_(*conditions)

    def _segment_match(self, terms: Sequence[str]) -> ColumnElement[bool]:
        if self._postgres:
            return cast(
                ColumnElement[bool],
                text(
                    f"{TRANSCRIPT_SEGMENT_TSVECTOR_SQL} @@ "
                    "to_tsquery('portuguese'::regconfig, :segment_tsquery)"
                ).bindparams(segment_tsquery=self._tsquery(terms)),
            )
        return self._like_all(TranscriptSegmentModel.text, terms)

    # --- consultas por tipo ------------------------------------------------------------

    def _document_visibility(self) -> ColumnElement[bool]:
        if self._is_admin:
            return true()
        return or_(
            DocumentModel.author_id == self._user.id,
            DocumentModel.status == DocumentStatus.IN_VALIDATION.value,
        )

    def _documents(self, terms: Sequence[str]) -> Select[str, datetime]:
        return (
            select(DocumentModel.id, DocumentModel.updated_at)
            .join(
                DocumentVersionModel,
                and_(
                    DocumentVersionModel.document_id == DocumentModel.id,
                    DocumentVersionModel.version_number == DocumentModel.current_version_number,
                ),
            )
            .where(
                DocumentModel.institution_id == self._institution_id,
                self._document_visibility(),
                self._document_match(terms),
            )
        )

    def _media(self, terms: Sequence[str]) -> Select[str, datetime]:
        return select(MediaModel.id, MediaModel.created_at).where(
            MediaModel.institution_id == self._institution_id,
            accessible_media_condition(self._user.id, self._user.role),
            self._like_all(MediaModel.original_filename, terms),
        )

    def _transcripts(self, terms: Sequence[str]) -> Select[str, datetime]:
        segment_match = exists().where(
            TranscriptSegmentModel.transcript_id == TranscriptModel.id,
            TranscriptSegmentModel.institution_id == self._institution_id,
            self._segment_match(terms),
        )
        speaker_match = exists().where(
            SpeakerModel.transcript_id == TranscriptModel.id,
            SpeakerModel.institution_id == self._institution_id,
            SpeakerModel.merged_into_id.is_(None),
            self._like_all(SpeakerModel.name, terms),
        )
        return (
            select(TranscriptModel.id, TranscriptModel.updated_at)
            .join(MediaModel, MediaModel.id == TranscriptModel.media_id)
            .where(
                TranscriptModel.institution_id == self._institution_id,
                MediaModel.institution_id == self._institution_id,
                accessible_media_condition(self._user.id, self._user.role),
                or_(segment_match, speaker_match),
            )
        )

    def _statement(self, search_type: SearchType, terms: Sequence[str]) -> Select[str, datetime]:
        if search_type == "document":
            return self._documents(terms)
        if search_type == "media":
            return self._media(terms)
        return self._transcripts(terms)

    # --- montagem do resultado ---------------------------------------------------------

    def search(
        self,
        query: str,
        types: Sequence[SearchType],
        page: int,
        page_size: int,
    ) -> SearchResult:
        terms = search_terms(query)
        counts: dict[SearchType, int] = dict.fromkeys(SEARCH_TYPES, 0)
        if not terms:
            return SearchResult(items=[], total=0, page=page, page_size=page_size, counts=counts)

        window = page * page_size
        candidates: list[tuple[datetime, SearchType, str]] = []
        for search_type in SEARCH_TYPES:
            statement = self._statement(search_type, terms)
            counts[search_type] = (
                self._db.scalar(select(func.count()).select_from(statement.subquery())) or 0
            )
            if search_type not in types or counts[search_type] == 0:
                continue
            sort_column = statement.selected_columns[1]
            id_column = statement.selected_columns[0]
            rows = self._db.execute(
                statement.order_by(sort_column.desc(), id_column.desc()).limit(window)
            ).all()
            candidates.extend((_aware(row[1]), search_type, str(row[0])) for row in rows)

        # Resultados mais recentes primeiro, intercalando os tipos.
        candidates.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        selected = candidates[(page - 1) * page_size : window]
        items = [self._hydrate(search_type, item_id, terms) for _, search_type, item_id in selected]
        total = sum(counts[search_type] for search_type in types)
        return SearchResult(
            items=[item for item in items if item is not None],
            total=total,
            page=page,
            page_size=page_size,
            counts=counts,
        )

    def _hydrate(
        self, search_type: SearchType, item_id: str, terms: Sequence[str]
    ) -> SearchHit | None:
        if search_type == "document":
            return self._document_hit(item_id, terms)
        if search_type == "media":
            return self._media_hit(item_id)
        return self._transcript_hit(item_id, terms)

    def _document_hit(self, document_id: str, terms: Sequence[str]) -> SearchHit | None:
        row = self._db.execute(
            select(DocumentModel, DocumentVersionModel.sections)
            .join(
                DocumentVersionModel,
                and_(
                    DocumentVersionModel.document_id == DocumentModel.id,
                    DocumentVersionModel.version_number == DocumentModel.current_version_number,
                ),
            )
            .where(DocumentModel.id == document_id)
        ).first()
        if row is None:
            return None
        document, sections = row
        snippet = None
        for content in (sections or {}).values():
            if isinstance(content, str) and (snippet := make_snippet(content, terms)):
                break
        return SearchHit(
            type="document",
            id=document.id,
            title=document.title,
            updated_at=_aware(document.updated_at),
            snippet=snippet,
            status=document.status,
        )

    def _media_hit(self, media_id: str) -> SearchHit | None:
        media = self._db.get(MediaModel, media_id)
        if media is None:
            return None
        return SearchHit(
            type="media",
            id=media.id,
            title=media.original_filename,
            updated_at=_aware(media.created_at),
            status=media.status,
            media_id=media.id,
        )

    def _transcript_hit(self, transcript_id: str, terms: Sequence[str]) -> SearchHit | None:
        row = self._db.execute(
            select(TranscriptModel, MediaModel.original_filename)
            .join(MediaModel, MediaModel.id == TranscriptModel.media_id)
            .where(TranscriptModel.id == transcript_id)
        ).first()
        if row is None:
            return None
        transcript, filename = row
        segment = self._db.scalar(
            select(TranscriptSegmentModel)
            .where(
                TranscriptSegmentModel.transcript_id == transcript.id,
                TranscriptSegmentModel.institution_id == self._institution_id,
                self._segment_match(terms),
            )
            .order_by(TranscriptSegmentModel.start_ms, TranscriptSegmentModel.id)
            .limit(1)
        )
        snippet = None
        if segment is not None:
            snippet = make_snippet(segment.text, terms) or segment.text[: SNIPPET_RADIUS * 2]
        return SearchHit(
            type="transcript",
            id=transcript.id,
            title=filename,
            updated_at=_aware(transcript.updated_at),
            snippet=snippet,
            media_id=transcript.media_id,
            segment_start_ms=segment.start_ms if segment is not None else None,
        )
