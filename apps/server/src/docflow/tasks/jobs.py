from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from celery import Task
from sqlalchemy import select, text

from docflow.application.ai_consent import AIProcessingDisabledError, ensure_ai_processing_enabled
from docflow.application.email_service import EmailNotificationService
from docflow.application.media_access import can_access_media
from docflow.application.usage import QuotaService
from docflow.core.config import Settings
from docflow.domain.document_generation import (
    DocumentGenerationOutput,
    field_placeholder_section,
)
from docflow.domain.documents import DocumentStatus
from docflow.domain.jobs import JobState, JobType
from docflow.domain.llm import (
    LLMGenerationResult,
    LLMProviderResponseError,
)
from docflow.domain.ports.llm import LLMProvider
from docflow.domain.ports.transcription import TranscriptionProvider
from docflow.domain.templates import (
    TemplateValidationError,
    validate_field_value,
    validate_fields_schema,
)
from docflow.domain.transcription import (
    TranscriptionInputError,
    TranscriptionRateLimitError,
    TranscriptionResult,
)
from docflow.domain.usage import QuotaAlert
from docflow.infra.audio import (
    AudioNormalizationCanceled,
    FFmpegAudioNormalizer,
)
from docflow.infra.database.models import (
    AuditLogModel,
    DocumentModel,
    DocumentVersionModel,
    InstitutionModel,
    JobModel,
    MediaModel,
    SpeakerModel,
    TemplateModel,
    TemplateVersionModel,
    TranscriptModel,
    TranscriptSegmentModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.infra.email.smtp import SMTPEmailSender
from docflow.infra.llm import create_llm_provider
from docflow.infra.storage import S3ObjectStorage
from docflow.infra.transcription import create_transcription_provider
from docflow.tasks.document_export import (
    DocumentExportRenderError,
    render_document_export,
)
from docflow.tasks.document_generation_agent import (
    DocumentGenerationChunkingError,
    DocumentGenerationRequests,
    build_document_generation_requests,
    document_generation_prompt_version,
    generate_document,
)

logger = logging.getLogger("docflow.jobs")
MAX_TRANSCRIPTION_RETRIES = 3
MAX_DOCUMENT_GENERATION_RETRIES = 3
MAX_DOCUMENT_EXPORT_RETRIES = 3
PRESIGNED_MEDIA_URL_TTL_SECONDS = 18_000


class DocumentGenerationInputError(ValueError):
    pass


class DocumentExportInputError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class _DocumentGenerationInput:
    template_version_id: str
    template_name: str
    category: str
    prompt_version: str
    fields_schema: list[dict[str, Any]]
    generation_requests: DocumentGenerationRequests
    evidence_segments: dict[str, dict[str, Any]]


def _notify_job_result(
    settings: Settings,
    session_factory: Any,
    job: JobModel,
    is_success: bool,
) -> None:
    with session_factory() as db:
        user = db.get(UserModel, job.requested_by_id)
    if user is None:
        return
    try:
        service = EmailNotificationService(sender=SMTPEmailSender(settings))
        service.send_job_completed_sync(
            recipient_email=user.email,
            recipient_name=user.name,
            job_title=f"{job.resource_type} {job.resource_id}",
            job_type=job.type,
            status="Concluído" if is_success else "Falhou",
            is_success=is_success,
            error_message=None if is_success else job.error,
        )
    except Exception as exc:
        logger.warning(
            "Falha ao enviar notificação do job %s: %s",
            job.id,
            exc,
        )


def _quota_service(settings: Settings, session_factory: Any) -> QuotaService:
    """Cotas no worker (BE-20): registra consumo e avisa o administrador por e-mail."""
    return QuotaService(settings, session_factory, SMTPEmailSender(settings))


def _is_job_canceled(session_factory: Any, job_id: str, institution_id: str) -> bool:
    with session_factory() as db:
        _set_tenant_context(db, institution_id)
        job: JobModel | None = db.get(JobModel, job_id)
        return (
            job is None
            or job.institution_id != institution_id
            or job.state in (JobState.CANCELED.value, JobState.COMPLETED.value)
        )


def _advance_job(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    progress: int,
) -> JobModel | None:
    with session_factory() as db:
        _set_tenant_context(db, institution_id)
        job: JobModel | None = db.get(JobModel, job_id)
        if job is None or job.institution_id != institution_id:
            return None
        if job.state in (JobState.CANCELED.value, JobState.COMPLETED.value):
            return job
        job.state = JobState.PROCESSING.value
        job.progress = progress
        db.commit()
        return job


def _persist_transcription(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    media_id: str,
    language: str,
    result: TranscriptionResult,
    quotas: QuotaService | None = None,
) -> tuple[str, JobModel | None, list[QuotaAlert]]:
    with session_factory() as db:
        job = db.scalar(
            select(JobModel)
            .where(
                JobModel.id == job_id,
                JobModel.institution_id == institution_id,
            )
            .with_for_update()
        )
        if job is None:
            return "not_found", None, []
        if job.state == JobState.CANCELED.value:
            return "canceled", job, []
        if job.state == JobState.COMPLETED.value:
            return "completed", job, []

        transcript_id = str(uuid4())
        transcript = TranscriptModel(
            id=transcript_id,
            institution_id=institution_id,
            media_id=media_id,
            language=result.language or language,
        )
        db.add(transcript)
        db.flush()
        speaker_ids = {speaker.id: str(uuid4()) for speaker in result.speakers}
        for speaker in result.speakers:
            db.add(
                SpeakerModel(
                    id=speaker_ids[speaker.id],
                    institution_id=institution_id,
                    transcript_id=transcript_id,
                    name=speaker.name,
                )
            )
        for segment in result.segments:
            db.add(
                TranscriptSegmentModel(
                    id=str(uuid4()),
                    institution_id=institution_id,
                    transcript_id=transcript_id,
                    speaker_id=speaker_ids.get(segment.speaker_id) if segment.speaker_id else None,
                    start_ms=segment.start_ms,
                    end_ms=segment.end_ms,
                    text=segment.text,
                    confidence=segment.confidence,
                )
            )
        job.progress = 100
        job.state = JobState.COMPLETED.value
        job.error = None
        alerts = (
            quotas.record_transcription(db, institution_id, job_id, result.duration_seconds)
            if quotas is not None
            else []
        )
        db.commit()
        return "completed", job, alerts


async def _transcribe_with_cancellation(
    provider: TranscriptionProvider,
    audio_path: str,
    *,
    language: str,
    expected_speakers: int | None,
    is_canceled: Callable[[], bool],
) -> TranscriptionResult | None:
    transcription = asyncio.create_task(
        provider.transcribe(
            audio_path,
            language=language,
            expected_speakers=expected_speakers,
        )
    )
    while True:
        done, _ = await asyncio.wait({transcription}, timeout=1)
        if done:
            return await transcription
        if await asyncio.to_thread(is_canceled):
            transcription.cancel()
            try:
                await transcription
            except asyncio.CancelledError:
                return None


def _update_progress(
    self: Task,
    session_factory: Any,
    job_id: str,
    institution_id: str,
    progress: int,
) -> str | None:
    job = _advance_job(session_factory, job_id, institution_id, progress)
    if job is None:
        return "not_found"
    if job.state == JobState.CANCELED.value:
        return "canceled"
    self.update_state(
        task_id=self.request.id,
        state="PROGRESS",
        meta={"job_id": job_id, "progress": progress},
    )
    return None


def _run_async(coroutine: Coroutine[Any, Any, Any]) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, coroutine).result()


def _mark_failed(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    error: Exception,
    attempts: int,
) -> JobModel | None:
    with session_factory() as db:
        _set_tenant_context(db, institution_id)
        job: JobModel | None = db.get(JobModel, job_id)
        if job is None or job.institution_id != institution_id:
            return None
        if job.state == JobState.CANCELED.value:
            return job
        job.state = JobState.FAILED.value
        job.attempts = max(job.attempts, attempts)
        job.error = str(error)[:2000]
        db.commit()
        return job


def _set_tenant_context(db: Any, institution_id: str) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.current_institution_id', :institution_id, true)"),
            {"institution_id": institution_id},
        )


def _load_document_generation_input(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    payload: dict[str, Any],
) -> _DocumentGenerationInput:
    template_version_id = payload.get("template_version_id")
    template_id = payload.get("template_id")
    transcript_ids = payload.get("transcript_ids")
    extra_context = payload.get("extra_context")
    if (
        not isinstance(template_version_id, str)
        or not isinstance(template_id, str)
        or not isinstance(transcript_ids, list)
        or not transcript_ids
        or any(not isinstance(transcript_id, str) for transcript_id in transcript_ids)
        or len(set(transcript_ids)) != len(transcript_ids)
        or (extra_context is not None and not isinstance(extra_context, str))
    ):
        raise DocumentGenerationInputError("Os dados do job de geração são inválidos")

    with session_factory() as db:
        _set_tenant_context(db, institution_id)
        job = db.scalar(
            select(JobModel).where(
                JobModel.id == job_id,
                JobModel.institution_id == institution_id,
            )
        )
        if job is None:
            raise DocumentGenerationInputError("Job de geração não encontrado")
        institution = db.get(InstitutionModel, institution_id)
        if institution is None or not institution.ai_processing_enabled:
            raise DocumentGenerationInputError(
                "O processamento por IA não está habilitado para esta instituição"
            )
        user = db.get(UserModel, job.requested_by_id)
        if user is None or user.institution_id != institution_id:
            raise DocumentGenerationInputError("Usuário solicitante não encontrado")

        template_version = db.scalar(
            select(TemplateVersionModel).where(
                TemplateVersionModel.id == template_version_id,
                (TemplateVersionModel.institution_id == institution_id)
                | (TemplateVersionModel.institution_id.is_(None)),
            )
        )
        if template_version is None:
            raise DocumentGenerationInputError("A versão selecionada do modelo não existe")
        if template_version.template_id != template_id:
            raise DocumentGenerationInputError(
                "A versão selecionada não corresponde ao modelo solicitado"
            )
        template = db.scalar(
            select(TemplateModel).where(
                TemplateModel.id == template_version.template_id,
                (TemplateModel.institution_id == institution_id)
                | (TemplateModel.institution_id.is_(None)),
            )
        )
        if template is None:
            raise DocumentGenerationInputError("O modelo selecionado não existe")
        try:
            validate_fields_schema(template_version.fields_schema)
        except TemplateValidationError as error:
            raise DocumentGenerationInputError(
                "O esquema de campos do modelo não é válido"
            ) from error

        transcripts = list(
            db.scalars(
                select(TranscriptModel).where(
                    TranscriptModel.id.in_(transcript_ids),
                    TranscriptModel.institution_id == institution_id,
                )
            ).all()
        )
        transcript_by_id = {transcript.id: transcript for transcript in transcripts}
        if set(transcript_by_id) != set(transcript_ids):
            raise DocumentGenerationInputError(
                "Uma ou mais transcrições do job não estão disponíveis"
            )
        for transcript in transcripts:
            media = db.get(MediaModel, transcript.media_id)
            if media is None or not can_access_media(
                db,
                media,
                UUID(institution_id),
                user.id,
                user.role,
            ):
                raise DocumentGenerationInputError(
                    "O usuário solicitante não tem mais acesso a uma transcrição selecionada"
                )

        transcript_sources: dict[str, dict[str, Any]] = {
            transcript_id: {
                "transcript_id": transcript_id,
                "language": transcript_by_id[transcript_id].language,
                "segments": [],
            }
            for transcript_id in transcript_ids
        }
        evidence_segments: dict[str, dict[str, Any]] = {}
        segment_rows = db.execute(
            select(TranscriptSegmentModel, SpeakerModel.name)
            .outerjoin(
                SpeakerModel,
                (SpeakerModel.id == TranscriptSegmentModel.speaker_id)
                & (SpeakerModel.institution_id == institution_id),
            )
            .where(
                TranscriptSegmentModel.transcript_id.in_(transcript_ids),
                TranscriptSegmentModel.institution_id == institution_id,
            )
            .order_by(
                TranscriptSegmentModel.transcript_id,
                TranscriptSegmentModel.start_ms,
                TranscriptSegmentModel.id,
            )
        ).all()
        if not segment_rows:
            raise DocumentGenerationInputError("As transcrições selecionadas não têm trechos")

        for segment, speaker_name in segment_rows:
            segment_data = {
                "transcript_id": segment.transcript_id,
                "segment_id": segment.id,
                "start_ms": segment.start_ms,
                "end_ms": segment.end_ms,
                "speaker": speaker_name,
                "text": segment.text,
            }
            transcript_sources[segment.transcript_id]["segments"].append(segment_data)
            evidence_segments[segment.id] = segment_data

        try:
            generation_requests = build_document_generation_requests(
                template={
                    "name": template.name,
                    "fields_schema": template_version.fields_schema,
                },
                transcripts=[transcript_sources[item] for item in transcript_ids],
                extra_context=extra_context,
            )
        except DocumentGenerationChunkingError as error:
            raise DocumentGenerationInputError(str(error)) from error

        return _DocumentGenerationInput(
            template_version_id=template_version.id,
            template_name=template.name,
            category=template.category,
            prompt_version=document_generation_prompt_version(template.category),
            fields_schema=template_version.fields_schema,
            generation_requests=generation_requests,
            evidence_segments=evidence_segments,
        )


def _normalize_generated_fields(
    fields_schema: list[dict[str, Any]],
    generation: DocumentGenerationOutput,
    evidence_segments: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    known_keys = {field["key"] for field in fields_schema}
    unknown_keys = set(generation.fields) - known_keys
    if unknown_keys:
        raise LLMProviderResponseError("A resposta contém campos que não existem no modelo")

    extracted_fields: dict[str, Any] = {}
    for field in fields_schema:
        key = field["key"]
        generated = generation.fields.get(key)
        if generated is None or generated.status == "PENDING":
            extracted_fields[key] = {
                "value": None,
                "status": "PENDING",
                "confidence": 0.0,
                "evidences": [],
                "missing_reason": (
                    generated.missing_reason
                    if generated is not None and generated.missing_reason
                    else "A transcrição não contém evidência suficiente para este campo."
                ),
                "source": "AI",
            }
            continue

        canonical_evidence: list[dict[str, Any]] = []
        invalid_evidence = False
        for evidence in generated.evidences:
            segment_id = str(evidence.segment_id)
            segment = evidence_segments.get(segment_id)
            normalized_quote = " ".join(evidence.quote.split()).casefold()
            normalized_text = (
                " ".join(str(segment["text"]).split()).casefold() if segment else ""
            )
            if segment is None or not normalized_quote or normalized_quote not in normalized_text:
                invalid_evidence = True
                break
            canonical_evidence.append(
                {
                    "transcript_id": segment["transcript_id"],
                    "segment_id": segment_id,
                    "start_ms": segment["start_ms"],
                    "end_ms": segment["end_ms"],
                    "quote": evidence.quote,
                }
            )

        if invalid_evidence or not canonical_evidence:
            extracted_fields[key] = {
                "value": None,
                "status": "PENDING",
                "confidence": 0.0,
                "evidences": [],
                "missing_reason": "A IA não forneceu evidência verificável para este campo.",
                "source": "AI",
            }
            continue

        try:
            if generated.value is not None:
                validate_field_value(field, generated.value)
            elif generated.status == "FILLED":
                raise TemplateValidationError("Valor ausente")
        except TemplateValidationError:
            extracted_fields[key] = {
                "value": None,
                "status": "PENDING",
                "confidence": 0.0,
                "evidences": [],
                "missing_reason": "O valor extraído não atende ao tipo ou às regras do modelo.",
                "source": "AI",
            }
            continue

        if generated.status == "AMBIGUOUS":
            extracted_fields[key] = {
                "value": generated.value,
                "status": "AMBIGUOUS",
                "confidence": generated.confidence,
                "evidences": canonical_evidence,
                "ambiguity_reason": (
                    generated.ambiguity_reason or "As evidências precisam de confirmação."
                ),
                "source": "AI",
            }
        else:
            extracted_fields[key] = {
                "value": generated.value,
                "status": "FILLED",
                "confidence": generated.confidence,
                "evidences": canonical_evidence,
                "source": "AI",
            }
    return extracted_fields


def _generation_sections(
    fields_schema: list[dict[str, Any]],
    extracted_fields: dict[str, Any],
) -> dict[str, str]:
    sections: dict[str, str] = {}
    for field in fields_schema:
        key = field["key"]
        value = extracted_fields[key]["value"]
        if value is not None:
            section = "\n".join(value) if isinstance(value, list) else value
        else:
            reason = extracted_fields[key].get(
                "missing_reason",
                extracted_fields[key].get("ambiguity_reason", ""),
            )
            section = field_placeholder_section(extracted_fields[key]["status"], reason)
        sections[key] = section
    return sections


async def _generate_document_with_cancellation(
    provider: LLMProvider,
    category: str,
    generation_requests: DocumentGenerationRequests,
    is_canceled: Callable[[], bool],
) -> LLMGenerationResult[DocumentGenerationOutput] | None:
    generation = asyncio.create_task(
        generate_document(
            provider,
            category=category,
            requests=generation_requests,
        )
    )
    while True:
        done, _ = await asyncio.wait({generation}, timeout=1)
        if done:
            return await generation
        if await asyncio.to_thread(is_canceled):
            generation.cancel()
            try:
                await generation
            except asyncio.CancelledError:
                return None


def _persist_generated_document(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    template_version_id: str,
    title: str,
    prompt_version: str,
    generation: LLMGenerationResult[DocumentGenerationOutput],
    sections: dict[str, str],
    extracted_fields: dict[str, Any],
    attempts: int,
    quotas: QuotaService | None = None,
) -> tuple[str, JobModel | None, list[QuotaAlert]]:
    with session_factory() as db:
        _set_tenant_context(db, institution_id)
        job = db.scalar(
            select(JobModel)
            .where(
                JobModel.id == job_id,
                JobModel.institution_id == institution_id,
            )
            .with_for_update()
        )
        if job is None:
            return "not_found", None, []
        if job.state == JobState.CANCELED.value:
            return "canceled", job, []
        if job.state == JobState.COMPLETED.value:
            return "completed", job, []
        institution = db.get(InstitutionModel, institution_id)
        if institution is None or not institution.ai_processing_enabled:
            raise DocumentGenerationInputError(
                "O processamento por IA foi desabilitado antes de salvar o documento"
            )
        user = db.get(UserModel, job.requested_by_id)
        if user is None or user.institution_id != institution_id:
            raise DocumentGenerationInputError("Usuário solicitante não encontrado")

        document = DocumentModel(
            id=job.resource_id,
            institution_id=institution_id,
            author_id=user.id,
            template_version_id=template_version_id,
            title=title[:255],
            status=DocumentStatus.DRAFT.value,
            current_version_number=1,
        )
        db.add(document)
        db.add(
            DocumentVersionModel(
                id=str(uuid4()),
                institution_id=institution_id,
                document_id=document.id,
                editor_id=user.id,
                version_number=1,
                title=document.title,
                sections=sections,
                extracted_fields=extracted_fields,
                status=DocumentStatus.DRAFT.value,
                change_type="CREATED",
                llm_provider=generation.provider,
                llm_model=generation.model,
                llm_input_tokens=generation.input_tokens,
                llm_output_tokens=generation.output_tokens,
            )
        )
        db.add(
            AuditLogModel(
                institution_id=institution_id,
                user_id=user.id,
                action="document.generated",
                resource_type="document",
                resource_id=document.id,
                details={
                    "template_version_id": template_version_id,
                    "provider": generation.provider,
                    "model": generation.model,
                    "prompt_version": prompt_version,
                    "input_tokens": generation.input_tokens,
                    "output_tokens": generation.output_tokens,
                    "attempts": generation.attempts,
                },
            )
        )
        job.state = JobState.COMPLETED.value
        job.progress = 100
        job.error = None
        job.attempts = max(job.attempts, attempts)
        alerts = (
            quotas.record_llm_tokens(
                db,
                institution_id,
                input_tokens=generation.input_tokens,
                output_tokens=generation.output_tokens,
                source_type="job",
                source_id=job_id,
                idempotency_key=f"job:{job_id}:llm",
            )
            if quotas is not None
            else []
        )
        db.commit()
        return "completed", job, alerts


def _fail_document_generation(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    error: Exception,
    attempts: int,
    settings: Settings,
) -> dict[str, Any]:
    failed_job = _mark_failed(
        session_factory,
        job_id,
        institution_id,
        error,
        attempts,
    )
    if failed_job is None:
        return {"job_id": job_id, "status": "not_found"}
    if failed_job.state == JobState.CANCELED.value:
        return {"job_id": job_id, "status": "canceled"}
    _notify_job_result(settings, session_factory, failed_job, is_success=False)
    return {"job_id": job_id, "status": "failed", "error": str(error)}


def _run_document_generation_job(
    self: Task,
    settings: Settings,
    session_factory: Any,
    job_id: str,
    institution_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    retry_number = int(getattr(self.request, "retries", 0))
    try:
        generation_input = _load_document_generation_input(
            session_factory,
            job_id,
            institution_id,
            payload,
        )
        if progress_result := _update_progress(self, session_factory, job_id, institution_id, 15):
            return {"job_id": job_id, "status": progress_result}

        provider = create_llm_provider(settings)

        def is_canceled() -> bool:
            return _is_job_canceled(session_factory, job_id, institution_id)

        if progress_result := _update_progress(self, session_factory, job_id, institution_id, 30):
            return {"job_id": job_id, "status": progress_result}
        generation = _run_async(
            _generate_document_with_cancellation(
                provider,
                generation_input.category,
                generation_input.generation_requests,
                is_canceled,
            )
        )
        if generation is None or is_canceled():
            return {"job_id": job_id, "status": "canceled"}

        extracted_fields = _normalize_generated_fields(
            generation_input.fields_schema,
            generation.value,
            generation_input.evidence_segments,
        )
        sections = _generation_sections(generation_input.fields_schema, extracted_fields)
        if progress_result := _update_progress(
            self,
            session_factory,
            job_id,
            institution_id,
            85,
        ):
            return {"job_id": job_id, "status": progress_result}

        quotas = _quota_service(settings, session_factory)
        result_status, completed_job, quota_alerts = _persist_generated_document(
            session_factory,
            job_id,
            institution_id,
            generation_input.template_version_id,
            generation_input.template_name,
            generation_input.prompt_version,
            generation,
            sections,
            extracted_fields,
            retry_number + 1,
            quotas=quotas,
        )
        quotas.notify(quota_alerts)
        if result_status != "completed":
            return {"job_id": job_id, "status": result_status}
        if completed_job is not None:
            self.update_state(
                task_id=self.request.id,
                state="PROGRESS",
                meta={
                    "job_id": job_id,
                    "progress": 100,
                    "document_id": completed_job.resource_id,
                },
            )
            _notify_job_result(settings, session_factory, completed_job, is_success=True)
            return {
                "job_id": job_id,
                "status": "completed",
                "progress": 100,
                "document_id": completed_job.resource_id,
            }
        return {"job_id": job_id, "status": "completed", "progress": 100}
    except DocumentGenerationInputError as exc:
        if _is_job_canceled(session_factory, job_id, institution_id):
            return {"job_id": job_id, "status": "canceled"}
        return _fail_document_generation(
            session_factory,
            job_id,
            institution_id,
            exc,
            retry_number + 1,
            settings,
        )
    except Exception as exc:
        if _is_job_canceled(session_factory, job_id, institution_id):
            return {"job_id": job_id, "status": "canceled"}
        logger.exception(
            "Falha ao gerar documento (job_id=%s, tentativa=%s)",
            job_id,
            retry_number + 1,
        )
        if retry_number >= MAX_DOCUMENT_GENERATION_RETRIES:
            return _fail_document_generation(
                session_factory,
                job_id,
                institution_id,
                exc,
                retry_number + 1,
                settings,
            )
        with session_factory() as db:
            job = db.get(JobModel, job_id)
            if job is None or job.institution_id != institution_id:
                return {"job_id": job_id, "status": "not_found"}
            if job.state == JobState.CANCELED.value:
                return {"job_id": job_id, "status": "canceled"}
            job.state = JobState.QUEUED.value
            job.attempts = max(job.attempts, retry_number + 1)
            job.error = str(exc)[:2000]
            db.commit()
        countdown = min(30 * (2**retry_number), 600)
        raise self.retry(exc=exc, countdown=countdown) from exc


@dataclass(frozen=True, slots=True)
class _ExportRequest:
    export_format: str
    version_number: int
    storage_bucket: str
    storage_key: str
    filename: str
    template_version_id: str | None


@dataclass(frozen=True, slots=True)
class _ExportContext:
    document_id: str
    title: str
    sections: Any
    extracted_fields: Any
    fields_schema: list[dict[str, Any]]
    template_format: str | None
    template_content: bytes | None


def _fail_job_response(
    settings: Settings,
    session_factory: Any,
    job_id: str,
    institution_id: str,
    exc: Exception,
    attempts: int,
) -> dict[str, Any]:
    failed_job = _mark_failed(session_factory, job_id, institution_id, exc, attempts)
    if failed_job is None:
        return {"job_id": job_id, "status": "not_found"}
    if failed_job.state == JobState.CANCELED.value:
        return {"job_id": job_id, "status": "canceled"}
    _notify_job_result(settings, session_factory, failed_job, is_success=False)
    return {"job_id": job_id, "status": "failed", "error": str(exc)}


def _requeue_job_for_retry(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    exc: Exception,
    attempts: int,
) -> dict[str, Any] | None:
    with session_factory() as db:
        _set_tenant_context(db, institution_id)
        job = db.get(JobModel, job_id)
        if job is None or job.institution_id != institution_id:
            return {"job_id": job_id, "status": "not_found"}
        if job.state == JobState.CANCELED.value:
            return {"job_id": job_id, "status": "canceled"}
        job.state = JobState.QUEUED.value
        job.attempts = max(job.attempts, attempts)
        job.error = str(exc)[:2000]
        db.commit()
    return None


def _parse_export_request(payload: dict[str, Any], expected_bucket: str) -> _ExportRequest:
    export_format = payload.get("format")
    version_number = payload.get("version_number")
    storage_bucket = payload.get("storage_bucket")
    storage_key = payload.get("storage_key")
    filename = payload.get("filename")
    template_version_id = payload.get("template_version_id")

    if not isinstance(export_format, str) or export_format not in {"DOCX", "PDF"}:
        raise DocumentExportInputError("Os dados do job de exportação são inválidos")
    if isinstance(version_number, bool) or not isinstance(version_number, int) or version_number < 1:
        raise DocumentExportInputError("Os dados do job de exportação são inválidos")
    if (
        not isinstance(storage_bucket, str)
        or storage_bucket != expected_bucket
        or not isinstance(storage_key, str)
    ):
        raise DocumentExportInputError("Os dados do job de exportação são inválidos")
    if not isinstance(filename, str) or re.fullmatch(r"[A-Za-z0-9._-]{1,120}", filename) is None:
        raise DocumentExportInputError("Os dados do job de exportação são inválidos")
    if template_version_id is not None and not isinstance(template_version_id, str):
        raise DocumentExportInputError("Os dados do job de exportação são inválidos")

    return _ExportRequest(
        export_format=export_format,
        version_number=version_number,
        storage_bucket=storage_bucket,
        storage_key=storage_key,
        filename=filename,
        template_version_id=template_version_id,
    )


def _load_export_template(
    db: Any,
    institution_id: str,
    template_version_id: str | None,
) -> tuple[str | None, bytes | None, list[dict[str, Any]]]:
    if template_version_id is None:
        return None, None, []
    template_version = db.scalar(
        select(TemplateVersionModel).where(
            TemplateVersionModel.id == template_version_id,
            (TemplateVersionModel.institution_id == institution_id)
            | (TemplateVersionModel.institution_id.is_(None)),
        )
    )
    if template_version is None:
        raise DocumentExportInputError("A versão do modelo não existe")
    template = db.scalar(
        select(TemplateModel).where(
            TemplateModel.id == template_version.template_id,
            (TemplateModel.institution_id == institution_id)
            | (TemplateModel.institution_id.is_(None)),
        )
    )
    if template is None:
        raise DocumentExportInputError("O modelo do documento não existe")
    return (
        template_version.body_format,
        template_version.body_content,
        list(template_version.fields_schema or []),
    )


def _load_export_context(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    request: _ExportRequest,
) -> tuple[dict[str, Any] | None, _ExportContext | None]:
    with session_factory() as db:
        _set_tenant_context(db, institution_id)
        job = db.scalar(
            select(JobModel).where(
                JobModel.id == job_id,
                JobModel.institution_id == institution_id,
                JobModel.type == JobType.DOCUMENT_EXPORT.value,
                JobModel.resource_type == "DOCUMENT",
            )
        )
        if job is None:
            raise DocumentExportInputError("Job de exportação não encontrado")
        if job.state == JobState.CANCELED.value:
            return {"job_id": job_id, "status": "canceled"}, None
        if job.state == JobState.COMPLETED.value:
            return {"job_id": job_id, "status": "completed", "progress": 100}, None

        document = db.scalar(
            select(DocumentModel).where(
                DocumentModel.id == job.resource_id,
                DocumentModel.institution_id == institution_id,
            )
        )
        user = db.get(UserModel, job.requested_by_id)
        if document is None or user is None or user.institution_id != institution_id:
            raise DocumentExportInputError("Documento ou solicitante da exportação não encontrado")
        if (
            document.author_id != user.id
            and user.role.strip().upper() != "ADMIN"
            and document.status != DocumentStatus.IN_VALIDATION.value
        ):
            raise DocumentExportInputError(
                "O solicitante não tem mais acesso ao documento exportado"
            )

        key_prefix = f"{institution_id}/documents/{document.id}/exports/{request.version_number}/"
        if not request.storage_key.startswith(key_prefix) or not request.storage_key.endswith(
            f"/{job_id}.{request.export_format.lower()}"
        ):
            raise DocumentExportInputError("A chave de storage da exportação é inválida")

        document_version = db.scalar(
            select(DocumentVersionModel).where(
                DocumentVersionModel.document_id == document.id,
                DocumentVersionModel.institution_id == institution_id,
                DocumentVersionModel.version_number == request.version_number,
            )
        )
        if document_version is None:
            raise DocumentExportInputError("A versão solicitada do documento não existe")
        if request.template_version_id != document.template_version_id:
            raise DocumentExportInputError(
                "A versão do modelo mudou desde a solicitação de exportação"
            )

        template_format, template_content, fields_schema = _load_export_template(
            db, institution_id, request.template_version_id
        )
        return None, _ExportContext(
            document_id=document.id,
            title=document_version.title,
            sections=document_version.sections,
            extracted_fields=document_version.extracted_fields,
            fields_schema=fields_schema,
            template_format=template_format,
            template_content=template_content,
        )


def _complete_export_job(
    session_factory: Any,
    storage: S3ObjectStorage,
    job_id: str,
    institution_id: str,
    request: _ExportRequest,
    document_id: str,
    attempts: int,
) -> tuple[dict[str, Any] | None, JobModel | None]:
    with session_factory() as db:
        _set_tenant_context(db, institution_id)
        job = db.scalar(
            select(JobModel)
            .where(JobModel.id == job_id, JobModel.institution_id == institution_id)
            .with_for_update()
        )
        if job is None:
            return {"job_id": job_id, "status": "not_found"}, None
        if job.state == JobState.CANCELED.value:
            storage.delete_object(bucket=request.storage_bucket, key=request.storage_key)
            return {"job_id": job_id, "status": "canceled"}, None
        if job.state == JobState.COMPLETED.value:
            return {"job_id": job_id, "status": "completed", "progress": 100}, None

        user = db.get(UserModel, job.requested_by_id)
        if user is None or user.institution_id != institution_id:
            raise DocumentExportInputError("Solicitante da exportação não encontrado")
        job.state = JobState.COMPLETED.value
        job.progress = 100
        job.error = None
        job.attempts = max(job.attempts, attempts)
        db.add(
            AuditLogModel(
                institution_id=institution_id,
                user_id=user.id,
                action="document.exported",
                resource_type="document",
                resource_id=document_id,
                details={
                    "job_id": job_id,
                    "version": request.version_number,
                    "format": request.export_format,
                    "storage_key": request.storage_key,
                },
            )
        )
        db.commit()
        return None, job


def _ensure_storage_configured(
    settings: Settings, error_cls: type[Exception], message: str
) -> None:
    if (
        not settings.storage_endpoint
        or not settings.storage_access_key
        or not settings.storage_secret_key
    ):
        raise error_cls(message)


def _build_storage(settings: Settings) -> S3ObjectStorage:
    return S3ObjectStorage(
        endpoint=str(settings.storage_endpoint),
        access_key=str(settings.storage_access_key),
        secret_key=str(settings.storage_secret_key),
        region=settings.storage_region,
    )


def _run_document_export_job(
    self: Task,
    settings: Settings,
    session_factory: Any,
    job_id: str,
    institution_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    retry_number = int(getattr(self.request, "retries", 0))
    try:
        request = _parse_export_request(payload, settings.storage_bucket_documents)
        early_response, context = _load_export_context(
            session_factory, job_id, institution_id, request
        )
        if early_response is not None or context is None:
            return early_response or {"job_id": job_id, "status": "not_found"}

        _ensure_storage_configured(
            settings, DocumentExportInputError, "Storage S3 não configurado para exportação"
        )
        if progress_result := _update_progress(self, session_factory, job_id, institution_id, 10):
            return {"job_id": job_id, "status": progress_result}
        storage = _build_storage(settings)

        rendered_content = render_document_export(
            title=context.title,
            sections=context.sections,
            extracted_fields=context.extracted_fields,
            fields_schema=context.fields_schema,
            template_format=context.template_format,
            template_content=context.template_content,
            export_format=request.export_format,
            libreoffice_binary=settings.libreoffice_binary,
            timeout_seconds=settings.libreoffice_timeout_seconds,
        )
        if progress_result := _update_progress(self, session_factory, job_id, institution_id, 85):
            return {"job_id": job_id, "status": progress_result}
        if _is_job_canceled(session_factory, job_id, institution_id):
            return {"job_id": job_id, "status": "canceled"}

        content_type = (
            "application/pdf"
            if request.export_format == "PDF"
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        storage.put_object(
            bucket=request.storage_bucket,
            key=request.storage_key,
            body=rendered_content,
            content_type=content_type,
        )
        early_done, completed_job = _complete_export_job(
            session_factory,
            storage,
            job_id,
            institution_id,
            request,
            context.document_id,
            retry_number + 1,
        )
        if early_done is not None:
            return early_done

        self.update_state(
            task_id=self.request.id,
            state="PROGRESS",
            meta={"job_id": job_id, "progress": 100, "document_id": context.document_id},
        )
        if completed_job is not None:
            _notify_job_result(settings, session_factory, completed_job, is_success=True)
        return {
            "job_id": job_id,
            "status": "completed",
            "progress": 100,
            "document_id": context.document_id,
        }
    except (DocumentExportInputError, DocumentExportRenderError) as exc:
        return _fail_job_response(
            settings, session_factory, job_id, institution_id, exc, retry_number + 1
        )
    except Exception as exc:
        if _is_job_canceled(session_factory, job_id, institution_id):
            return {"job_id": job_id, "status": "canceled"}
        if retry_number >= MAX_DOCUMENT_EXPORT_RETRIES:
            return _fail_job_response(
                settings, session_factory, job_id, institution_id, exc, retry_number + 1
            )
        requeue_response = _requeue_job_for_retry(
            session_factory, job_id, institution_id, exc, retry_number + 1
        )
        if requeue_response is not None:
            return requeue_response
        countdown = min(30 * (2**retry_number), 600)
        raise self.retry(exc=exc, countdown=countdown) from exc


def _build_worker_settings(app_config: Any) -> Settings:
    return Settings(
        database_url=str(app_config.docflow_database_url),
        storage_endpoint=app_config.docflow_storage_endpoint,
        storage_access_key=app_config.docflow_storage_access_key,
        storage_secret_key=app_config.docflow_storage_secret_key,
        storage_region=str(app_config.docflow_storage_region),
        storage_bucket_media_raw=str(app_config.docflow_storage_bucket_media_raw),
        storage_bucket_documents=str(app_config.docflow_storage_bucket_documents),
        ffmpeg_binary=str(app_config.docflow_ffmpeg_binary),
        ffmpeg_timeout_seconds=float(app_config.docflow_ffmpeg_timeout_seconds),
        libreoffice_binary=str(getattr(app_config, "docflow_libreoffice_binary", "soffice")),
        libreoffice_timeout_seconds=int(
            getattr(app_config, "docflow_libreoffice_timeout_seconds", 300)
        ),
        transcription_provider=str(app_config.docflow_transcription_provider),
        deepgram_api_key=str(app_config.docflow_deepgram_api_key),
        deepgram_api_url=str(app_config.docflow_deepgram_api_url),
        deepgram_model=str(app_config.docflow_deepgram_model),
        deepgram_timeout_seconds=float(app_config.docflow_deepgram_timeout_seconds),
        llm_provider=str(app_config.docflow_llm_provider),
        gemini_api_key=str(app_config.docflow_gemini_api_key),
        gemini_model=str(app_config.docflow_gemini_model),
        llm_timeout_seconds=float(app_config.docflow_llm_timeout_seconds),
        llm_max_retries=int(app_config.docflow_llm_max_retries),
        llm_max_output_tokens=int(app_config.docflow_llm_max_output_tokens),
    )


def _claim_job_for_processing(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    attempts: int,
) -> tuple[dict[str, Any] | None, tuple[str, dict[str, Any], str] | None]:
    with session_factory() as db:
        _set_tenant_context(db, institution_id)
        job: JobModel | None = db.get(JobModel, job_id)
        if job is None or job.institution_id != institution_id:
            return {"job_id": job_id, "status": "not_found"}, None
        if job.state == JobState.CANCELED.value:
            return {"job_id": job_id, "status": "canceled"}, None
        if job.state == JobState.COMPLETED.value:
            return {"job_id": job_id, "status": "completed", "progress": 100}, None
        job.state = JobState.PROCESSING.value
        job.progress = 0
        job.error = None
        job.attempts = max(job.attempts, attempts)
        claimed = (job.resource_id, dict(job.payload or {}), job.type)
        db.commit()
    return None, claimed


def _parse_transcription_options(payload: dict[str, Any]) -> tuple[str, int | None]:
    language = payload.get("language", "pt-BR")
    if not isinstance(language, str):
        raise TranscriptionInputError("O idioma da transcrição é inválido")
    expected_speakers = payload.get("expected_speakers")
    if expected_speakers is not None and (
        isinstance(expected_speakers, bool)
        or not isinstance(expected_speakers, int)
        or expected_speakers < 1
    ):
        raise TranscriptionInputError("O número esperado de falantes deve ser positivo")
    return language, expected_speakers


def _load_transcription_media(
    session_factory: Any,
    institution_id: str,
    media_id: str,
) -> tuple[str, str]:
    with session_factory() as db:
        media: MediaModel | None = db.get(MediaModel, media_id)
        if (
            media is None
            or media.institution_id != institution_id
            or media.status != "READY"
            or media.has_audio is not True
        ):
            raise TranscriptionInputError(
                "A mídia não está disponível ou não contém áudio validado"
            )
        # RN-15: a habilitação pode ter sido revogada depois de o job entrar na fila.
        try:
            ensure_ai_processing_enabled(db, institution_id)
        except AIProcessingDisabledError as error:
            raise TranscriptionInputError(str(error)) from error
        return media.storage_bucket, media.storage_key


def _run_transcription_job(
    self: Task,
    settings: Settings,
    session_factory: Any,
    job_id: str,
    institution_id: str,
    media_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    retry_number = int(getattr(self.request, "retries", 0))
    try:
        _ensure_storage_configured(
            settings, TranscriptionInputError, "Storage S3 não configurado para transcrição"
        )
        bucket, key = _load_transcription_media(session_factory, institution_id, media_id)

        if progress_result := _update_progress(self, session_factory, job_id, institution_id, 5):
            return {"job_id": job_id, "status": progress_result}

        storage = _build_storage(settings)

        media_url = storage.presign_object(
            bucket=bucket,
            key=key,
            expires_seconds=max(
                PRESIGNED_MEDIA_URL_TTL_SECONDS,
                int(settings.ffmpeg_timeout_seconds) + 900,
            ),
        )
        normalizer = FFmpegAudioNormalizer(settings.ffmpeg_binary, settings.ffmpeg_timeout_seconds)

        def is_canceled() -> bool:
            return _is_job_canceled(session_factory, job_id, institution_id)

        with normalizer.normalize(media_url, is_canceled=is_canceled) as audio_path:
            if is_canceled():
                return {"job_id": job_id, "status": "canceled"}
            if progress_result := _update_progress(
                self, session_factory, job_id, institution_id, 35
            ):
                return {"job_id": job_id, "status": progress_result}

            language, expected_speakers = _parse_transcription_options(payload)
            provider = create_transcription_provider(settings)
            if progress_result := _update_progress(
                self, session_factory, job_id, institution_id, 50
            ):
                return {"job_id": job_id, "status": progress_result}
            result = _run_async(
                _transcribe_with_cancellation(
                    provider,
                    str(audio_path),
                    language=language,
                    expected_speakers=expected_speakers,
                    is_canceled=is_canceled,
                )
            )
            if result is None or is_canceled():
                return {"job_id": job_id, "status": "canceled"}
            if progress_result := _update_progress(
                self, session_factory, job_id, institution_id, 90
            ):
                return {"job_id": job_id, "status": progress_result}

        quotas = _quota_service(settings, session_factory)
        status, completed_job, quota_alerts = _persist_transcription(
            session_factory, job_id, institution_id, media_id, language, result, quotas=quotas
        )
        quotas.notify(quota_alerts)
        if status != "completed":
            return {"job_id": job_id, "status": status}
        if completed_job is not None:
            self.update_state(
                task_id=self.request.id,
                state="PROGRESS",
                meta={"job_id": job_id, "progress": 100},
            )
            _notify_job_result(settings, session_factory, completed_job, is_success=True)
        return {"job_id": job_id, "status": "completed", "progress": 100}
    except AudioNormalizationCanceled:
        return {"job_id": job_id, "status": "canceled"}
    except Exception as exc:
        if _is_job_canceled(session_factory, job_id, institution_id):
            return {"job_id": job_id, "status": "canceled"}
        if isinstance(exc, TranscriptionInputError) or retry_number >= MAX_TRANSCRIPTION_RETRIES:
            return _fail_job_response(
                settings, session_factory, job_id, institution_id, exc, retry_number + 1
            )
        requeue_response = _requeue_job_for_retry(
            session_factory, job_id, institution_id, exc, retry_number + 1
        )
        if requeue_response is not None:
            return requeue_response
        retry_after = (
            exc.retry_after_seconds if isinstance(exc, TranscriptionRateLimitError) else None
        )
        countdown = min(30 * (2**retry_number), 600)
        if retry_after is not None:
            countdown = min(max(0, int(retry_after)), 600)
        raise self.retry(exc=exc, countdown=countdown) from exc


def run_job_impl(self: Task, job_id: str, institution_id: str) -> dict[str, Any]:
    settings = _build_worker_settings(self.app.conf)
    session_factory = create_session_factory(settings)
    retry_number = int(getattr(self.request, "retries", 0))

    early_response, claimed = _claim_job_for_processing(
        session_factory, job_id, institution_id, retry_number + 1
    )
    if early_response is not None or claimed is None:
        return early_response or {"job_id": job_id, "status": "not_found"}

    media_id, payload, job_type = claimed
    if job_type == JobType.VIDEO_COMPRESSION.value:
        # A compressão tem task própria na fila `cpu` (WK-09); isto só cobre mensagens
        # publicadas na task genérica.
        from docflow.tasks.compression import compress_video_impl

        return compress_video_impl(self, job_id, institution_id)
    if job_type == JobType.DOCUMENT_EXPORT.value:
        return _run_document_export_job(
            self, settings, session_factory, job_id, institution_id, payload
        )
    if job_type == JobType.DOCUMENT_GENERATION.value:
        return _run_document_generation_job(
            self, settings, session_factory, job_id, institution_id, payload
        )
    if job_type != JobType.TRANSCRIPTION.value:
        return _fail_job_response(
            settings,
            session_factory,
            job_id,
            institution_id,
            TranscriptionInputError(f"Tipo de job não suportado: {job_type}"),
            retry_number + 1,
        )
    return _run_transcription_job(
        self, settings, session_factory, job_id, institution_id, media_id, payload
    )
