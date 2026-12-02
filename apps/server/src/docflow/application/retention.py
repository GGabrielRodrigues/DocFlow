"""Rotina de retenção de mídias e transcrições (BE-21, RF-30, RN-14).

Ao atingir o prazo `Institution.retention_days`, a mídia original (objetos nos buckets
`media-raw` e `media-processed`) é removida do storage e seus dados derivados (transcrições,
falantes, trechos, histórico de edição, compartilhamentos e sessão de upload) são excluídos.
Mídias geradas por compressão são mídias como as outras e expiram pela própria data de criação.
Documentos e suas versões não são tocados: documentos aprovados permanecem (RN-14), e a trilha
de auditoria nunca é expurgada por esta rotina.

A execução é idempotente e isolada por instituição. Cada mídia é tratada separadamente: se o
storage falhar, a mídia continua no banco e é reprocessada na próxima execução; se o banco
falhar depois do storage, a próxima execução repete a remoção (sem objetos, nada a apagar) e
conclui a exclusão dos registros.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import cast

from sqlalchemy import Table, delete, select, text, update
from sqlalchemy.orm import Session, sessionmaker

from docflow.application.usage import QuotaService
from docflow.domain.audit import AuditAction, AuditResourceType
from docflow.domain.lgpd import retention_cutoff
from docflow.infra.database.models import (
    AuditLogModel,
    InstitutionModel,
    MediaModel,
    MediaShareModel,
    MediaUploadSessionModel,
    SpeakerModel,
    TranscriptEditModel,
    TranscriptModel,
    TranscriptSegmentModel,
)
from docflow.infra.storage import ObjectStorage, StorageError

logger = logging.getLogger("docflow.retention")

DEFAULT_BATCH_SIZE = 200


@dataclass(slots=True)
class RetentionReport:
    """Resumo de uma execução da rotina (sem dados pessoais, apenas identificadores)."""

    institutions_scanned: int = 0
    purged_media_ids: list[str] = field(default_factory=list)
    failed_media_ids: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "institutions_scanned": self.institutions_scanned,
            "purged_media": len(self.purged_media_ids),
            "failed_media": len(self.failed_media_ids),
            "failed_media_ids": list(self.failed_media_ids),
        }


def _set_tenant_context(db: Session, institution_id: str, *, purge: bool = False) -> None:
    if db.get_bind().dialect.name != "postgresql":
        return
    db.execute(
        text("SELECT set_config('app.current_institution_id', :institution_id, true)"),
        {"institution_id": institution_id},
    )
    if purge:
        # Libera, só nesta transação, a exclusão do histórico append-only de edições
        # de transcrição (trigger ajustado na migração 0018_retention_lgpd).
        db.execute(text("SELECT set_config('app.lgpd_purge', 'on', true)"))


class MediaRetentionService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        storage: ObjectStorage,
        quotas: QuotaService,
        *,
        extra_buckets: Sequence[str] = (),
        batch_size: int = DEFAULT_BATCH_SIZE,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.session_factory = session_factory
        self.storage = storage
        self.quotas = quotas
        self.extra_buckets = tuple(extra_buckets)
        self.batch_size = batch_size
        self.clock = clock

    def purge_expired_media(self, institution_id: str | None = None) -> RetentionReport:
        """Remove as mídias expiradas de todas as instituições (ou só da informada)."""
        report = RetentionReport()
        now = self.clock()
        for tenant_id, retention_days in self._institutions(institution_id):
            report.institutions_scanned += 1
            cutoff = retention_cutoff(now, retention_days)
            for media_id, bucket in self._expired_media(tenant_id, cutoff):
                if not self._remove_objects(tenant_id, media_id, bucket):
                    report.failed_media_ids.append(media_id)
                    continue
                try:
                    removed = self._delete_records(tenant_id, media_id, cutoff, retention_days)
                except Exception:
                    logger.exception(
                        "Falha ao excluir os registros da mídia expirada",
                        extra={"institution_id": tenant_id, "media_id": media_id},
                    )
                    report.failed_media_ids.append(media_id)
                    continue
                if removed:
                    report.purged_media_ids.append(media_id)
        logger.info(
            "Rotina de retenção concluída", extra={"event": "retention_purge", **report.as_dict()}
        )
        return report

    def _institutions(self, institution_id: str | None) -> list[tuple[str, int]]:
        with self.session_factory() as db:
            statement = select(InstitutionModel.id, InstitutionModel.retention_days)
            if institution_id is not None:
                statement = statement.where(InstitutionModel.id == institution_id)
            return [
                (row[0], int(row[1])) for row in db.execute(statement.order_by(InstitutionModel.id))
            ]

    def _expired_media(self, institution_id: str, cutoff: datetime) -> list[tuple[str, str]]:
        with self.session_factory() as db:
            _set_tenant_context(db, institution_id)
            rows = db.execute(
                select(MediaModel.id, MediaModel.storage_bucket)
                .where(
                    MediaModel.institution_id == institution_id,
                    MediaModel.created_at < cutoff,
                )
                .order_by(MediaModel.created_at)
                .limit(self.batch_size)
            )
            return [(row[0], row[1]) for row in rows]

    def _remove_objects(self, institution_id: str, media_id: str, bucket: str) -> bool:
        # Os objetos da mídia (original e derivados) ficam sob `<institution_id>/<media_id>/`.
        prefix = f"{institution_id}/{media_id}/"
        buckets = dict.fromkeys((bucket, *self.extra_buckets))
        for target in buckets:
            try:
                self.storage.delete_prefix(bucket=target, prefix=prefix)
            except (StorageError, NotImplementedError, OSError):
                logger.exception(
                    "Falha ao remover objetos da mídia expirada; nova tentativa na próxima execução",
                    extra={
                        "institution_id": institution_id,
                        "media_id": media_id,
                        "bucket": target,
                    },
                )
                return False
        return True

    def _delete_records(
        self,
        institution_id: str,
        media_id: str,
        cutoff: datetime,
        retention_days: int,
    ) -> bool:
        with self.session_factory() as db:
            _set_tenant_context(db, institution_id, purge=True)
            media = db.scalar(
                select(MediaModel).where(
                    MediaModel.id == media_id,
                    MediaModel.institution_id == institution_id,
                    MediaModel.created_at < cutoff,
                )
            )
            if media is None:
                return False
            transcript_ids = list(
                db.scalars(
                    select(TranscriptModel.id).where(
                        TranscriptModel.media_id == media_id,
                        TranscriptModel.institution_id == institution_id,
                    )
                )
            )
            if transcript_ids:
                # O histórico de edições é append-only no ORM: sai pela tabela (Core).
                edits = cast(Table, TranscriptEditModel.__table__)
                db.execute(
                    delete(edits).where(
                        edits.c.transcript_id.in_(transcript_ids),
                        edits.c.institution_id == institution_id,
                    )
                )
                for model in (TranscriptSegmentModel, SpeakerModel):
                    db.execute(
                        delete(model).where(
                            model.transcript_id.in_(transcript_ids),
                            model.institution_id == institution_id,
                        )
                    )
                db.execute(delete(TranscriptModel).where(TranscriptModel.id.in_(transcript_ids)))
            db.execute(delete(MediaShareModel).where(MediaShareModel.media_id == media_id))
            db.execute(
                delete(MediaUploadSessionModel).where(
                    MediaUploadSessionModel.media_id == media_id,
                    MediaUploadSessionModel.institution_id == institution_id,
                )
            )
            # Cópias comprimidas (WK-09) são mídias próprias, com prazo contado da própria
            # criação; perdem só o vínculo com a original (o FK já faz SET NULL no Postgres).
            db.execute(
                update(MediaModel)
                .where(
                    MediaModel.source_media_id == media_id,
                    MediaModel.institution_id == institution_id,
                )
                .values(source_media_id=None)
            )
            # Devolve à cota de armazenamento o que a mídia ocupava, como na exclusão manual (BE-20).
            self.quotas.record_media_released(db, institution_id, media_id)
            db.delete(media)
            db.add(
                AuditLogModel(
                    institution_id=institution_id,
                    user_id=None,
                    action=AuditAction.MEDIA_EXPIRED.value,
                    resource_type=AuditResourceType.MEDIA.value,
                    resource_id=media_id,
                    details={
                        "reason": "retention_policy",
                        "retention_days": retention_days,
                        "transcripts_removed": len(transcript_ids),
                    },
                )
            )
            db.commit()
            return True
