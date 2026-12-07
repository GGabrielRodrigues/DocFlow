from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from docflow.domain.document_generation import (
    DocumentGenerationOutput,
    GeneratedEvidenceReference,
    GeneratedFieldValue,
)
from docflow.domain.evals import (
    DiarizationSegment,
    DocumentCaseEvalResult,
    EvalReport,
    EvalThresholds,
    EvaluationChecks,
    ExpectedField,
    TranscriptionCaseEvalResult,
    compute_der,
    compute_wer,
    DocumentCaseEvalInput,
    evaluate_document_case,
    summarize_document_evals,
    summarize_transcription_evals,
)
from docflow.domain.llm import LLMProviderUnavailableError
from docflow.domain.ports.llm import LLMProvider
from docflow.domain.ports.transcription import TranscriptionProvider
from docflow.domain.templates import validate_fields_schema
from docflow.infra.llm import FakeLLMProvider
from docflow.tasks.document_generation_agent import (
    build_document_generation_requests,
    document_generation_prompt_version,
    generate_document,
)


class EvalDatasetError(ValueError):
    """Erro ao carregar ou validar um caso do conjunto de avaliação."""


@dataclass(frozen=True, slots=True)
class DocumentEvalCase:
    case_id: str
    template_key: str
    institution_type: str
    fields_schema: list[dict[str, Any]]
    additional_context: str | None
    transcript: dict[str, Any]
    expected_extracted_fields: dict[str, ExpectedField]
    evaluation_checks: EvaluationChecks
    source_path: Path


@dataclass(frozen=True, slots=True)
class TranscriptionEvalCase:
    case_id: str
    language: str
    audio_path: Path | None
    reference_segments: list[dict[str, Any]]
    baseline_hypothesis_segments: list[dict[str, Any]] | None
    source_path: Path


def _stable_segment_uuid(case_id: str, segment_id: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"docflow:eval:{case_id}:segment:{segment_id}")


def _stable_transcript_uuid(case_id: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"docflow:eval:{case_id}:transcript")


def load_document_eval_cases(dataset_dir: Path) -> list[DocumentEvalCase]:
    """Carrega e valida casos de documentos anonimizados no diretório informado."""
    if not dataset_dir.is_dir():
        raise EvalDatasetError(f"Diretório de avaliação não encontrado: {dataset_dir}")

    cases: list[DocumentEvalCase] = []
    for path in sorted(dataset_dir.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise EvalDatasetError(f"Arquivo de caso inválido: {path}")
        if raw.get("anonymized") is not True:
            raise EvalDatasetError(
                f"Caso {path.name} não possui anonymized=true (obrigatório por LGPD)"
            )
        fields_schema = raw.get("fields_schema")
        if not isinstance(fields_schema, list):
            raise EvalDatasetError(f"Caso {path.name} sem fields_schema válido")
        validate_fields_schema(fields_schema)

        expected_raw = raw.get("expected_extracted_fields")
        if not isinstance(expected_raw, dict) or not expected_raw:
            raise EvalDatasetError(f"Caso {path.name} sem expected_extracted_fields")
        expected_fields = {
            str(key): ExpectedField.model_validate(val) for key, val in expected_raw.items()
        }
        checks = EvaluationChecks.model_validate(raw.get("evaluation_checks") or {})

        transcript = raw.get("transcript")
        if not isinstance(transcript, dict) or not isinstance(transcript.get("segments"), list):
            raise EvalDatasetError(f"Caso {path.name} sem transcrição com segmentos")

        cases.append(
            DocumentEvalCase(
                case_id=str(raw["case_id"]),
                template_key=str(raw["template_key"]),
                institution_type=str(raw.get("institution_type", "PUBLIC_AGENCY")),
                fields_schema=fields_schema,
                additional_context=(
                    str(raw["additional_context"])
                    if raw.get("additional_context") is not None
                    else None
                ),
                transcript=transcript,
                expected_extracted_fields=expected_fields,
                evaluation_checks=checks,
                source_path=path,
            )
        )

    if not cases:
        raise EvalDatasetError(f"Nenhum caso de documento (*.json) encontrado em {dataset_dir}")
    return cases


def load_transcription_eval_cases(dataset_dir: Path) -> list[TranscriptionEvalCase]:
    """Carrega casos de transcrição (WER/DER) de <dataset_dir>/transcriptions/*.json."""
    transcriptions_dir = dataset_dir / "transcriptions"
    if not transcriptions_dir.is_dir():
        return []

    cases: list[TranscriptionEvalCase] = []
    for path in sorted(transcriptions_dir.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise EvalDatasetError(f"Arquivo de transcrição inválido: {path}")
        if raw.get("anonymized") is not True:
            raise EvalDatasetError(
                f"Caso de transcrição {path.name} não possui anonymized=true"
            )
        ref = raw.get("reference")
        if not isinstance(ref, dict) or not isinstance(ref.get("segments"), list):
            raise EvalDatasetError(f"Caso de transcrição {path.name} sem reference.segments")

        raw_audio = raw.get("audio_path")
        audio_path = (path.parent / str(raw_audio)).resolve() if raw_audio else None

        baseline_hyp = raw.get("baseline_hypothesis")
        hyp_segments = (
            baseline_hyp.get("segments")
            if isinstance(baseline_hyp, dict) and isinstance(baseline_hyp.get("segments"), list)
            else None
        )

        cases.append(
            TranscriptionEvalCase(
                case_id=str(raw["case_id"]),
                language=str(raw.get("language", "pt-BR")),
                audio_path=audio_path,
                reference_segments=ref["segments"],
                baseline_hypothesis_segments=hyp_segments,
                source_path=path,
            )
        )
    return cases


def build_golden_fake_output(case: DocumentEvalCase) -> DocumentGenerationOutput:
    """Constrói uma resposta determinística do gabarito para validar o pipeline em modo fake."""
    fields: dict[str, GeneratedFieldValue] = {}
    for key, expected in case.expected_extracted_fields.items():
        evidences = [
            GeneratedEvidenceReference(
                segment_id=_stable_segment_uuid(case.case_id, ev.segment_id),
                quote=ev.quote,
            )
            for ev in expected.evidences
        ]
        fields[key] = GeneratedFieldValue(
            value=expected.value,
            status=expected.status,
            confidence=0.95 if expected.status == "FILLED" else 0.5,
            evidences=evidences,
            missing_reason=expected.missing_reason,
            ambiguity_reason=expected.ambiguity_reason,
        )
    return DocumentGenerationOutput(fields=fields)


def _prepare_wk06_inputs(
    case: DocumentEvalCase,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, str], dict[str, str]]:
    speakers_by_id: dict[str, str] = {}
    for speaker in case.transcript.get("speakers", []):
        spk_id = str(speaker["speaker_id"])
        speakers_by_id[spk_id] = str(speaker.get("renamed_name") or speaker.get("label") or spk_id)

    segment_uuid_to_id: dict[str, str] = {}
    transcript_segments_text: dict[str, str] = {}
    wk06_segments: list[dict[str, Any]] = []

    for seg in case.transcript["segments"]:
        canonical_id = str(seg["segment_id"])
        seg_uuid = _stable_segment_uuid(case.case_id, canonical_id)
        segment_uuid_to_id[str(seg_uuid)] = canonical_id
        transcript_segments_text[canonical_id] = str(seg["text"])
        wk06_segments.append(
            {
                "segment_id": str(seg_uuid),
                "speaker": speakers_by_id.get(str(seg.get("speaker_id", "")), "Falante"),
                "start_ms": int(seg["start_ms"]),
                "end_ms": int(seg["end_ms"]),
                "confidence": seg.get("confidence"),
                "text": str(seg["text"]),
            }
        )

    template_payload: dict[str, Any] = {
        "category": case.template_key,
        "fields_schema": case.fields_schema,
    }
    transcripts_payload: list[dict[str, Any]] = [
        {
            "transcript_id": str(_stable_transcript_uuid(case.case_id)),
            "language": str(case.transcript.get("language", "pt-BR")),
            "segments": wk06_segments,
        }
    ]
    return template_payload, transcripts_payload, segment_uuid_to_id, transcript_segments_text


# Esperas entre tentativas quando o provedor está indisponível (ex.: 503 por alta
# demanda no Gemini). Em produção quem retenta é o Celery; nas evals, sem isso, o
# primeiro 503 derrubava a suíte inteira.
UNAVAILABLE_RETRY_DELAYS_SECONDS: tuple[float, ...] = (10.0, 30.0, 60.0)


async def _generate_with_retry(
    provider: LLMProvider,
    *,
    category: str,
    requests: Any,
    retry_delays: Sequence[float],
) -> Any:
    for delay in retry_delays:
        try:
            return await generate_document(provider, category=category, requests=requests)
        except LLMProviderUnavailableError:
            await asyncio.sleep(delay)
    return await generate_document(provider, category=category, requests=requests)


async def run_eval_suite(
    *,
    dataset_dir: Path,
    llm_provider: LLMProvider | None = None,
    transcription_provider: TranscriptionProvider | None = None,
    thresholds: EvalThresholds | None = None,
    run_id: str | None = None,
    unavailable_retry_delays: Sequence[float] = UNAVAILABLE_RETRY_DELAYS_SECONDS,
) -> EvalReport:
    """Executa a suíte completa de avaliação (documentos + transcrições) e devolve EvalReport."""
    active_thresholds = thresholds or EvalThresholds()
    doc_cases = load_document_eval_cases(dataset_dir)
    tr_cases = load_transcription_eval_cases(dataset_dir)

    doc_results: list[DocumentCaseEvalResult] = []
    prompt_versions: dict[str, str] = {}
    provider_name = "fake"
    model_name = "fake-golden"

    for case in doc_cases:
        template_payload, transcripts_payload, seg_uuid_to_id, seg_texts = _prepare_wk06_inputs(case)
        requests = build_document_generation_requests(
            template=template_payload,
            transcripts=transcripts_payload,
            extra_context=case.additional_context,
        )
        prompt_version = document_generation_prompt_version(case.template_key)
        prompt_versions[case.template_key] = prompt_version

        active_provider: LLMProvider
        if llm_provider is None:
            active_provider = FakeLLMProvider(responses=[build_golden_fake_output(case)])
        else:
            active_provider = llm_provider

        gen_result = await _generate_with_retry(
            active_provider,
            category=case.template_key,
            requests=requests,
            retry_delays=unavailable_retry_delays,
        )
        provider_name = gen_result.provider
        model_name = gen_result.model

        doc_results.append(
            evaluate_document_case(
                DocumentCaseEvalInput(
                    case_id=case.case_id,
                    template_key=case.template_key,
                    prompt_version=prompt_version,
                    provider=gen_result.provider,
                    model=gen_result.model,
                    fields_schema=case.fields_schema,
                    transcript_segments=seg_texts,
                    expected_fields=case.expected_extracted_fields,
                    checks=case.evaluation_checks,
                    predicted=gen_result.value,
                    segment_uuid_to_id=seg_uuid_to_id,
                    input_tokens=gen_result.input_tokens,
                    output_tokens=gen_result.output_tokens,
                    attempts=gen_result.attempts,
                )
            )
        )

    tr_results: list[TranscriptionCaseEvalResult] = []
    for tr_case in tr_cases:
        ref_text = " ".join(str(seg["text"]) for seg in tr_case.reference_segments)
        ref_diar = [
            DiarizationSegment(
                start_ms=int(seg["start_ms"]),
                end_ms=int(seg["end_ms"]),
                speaker_id=str(seg["speaker_id"]),
            )
            for seg in tr_case.reference_segments
        ]

        if transcription_provider is not None and tr_case.audio_path and tr_case.audio_path.is_file():
            result = await transcription_provider.transcribe(
                str(tr_case.audio_path),
                language=tr_case.language,
            )
            hyp_text = result.text
            hyp_diar = [
                DiarizationSegment(
                    start_ms=seg.start_ms,
                    end_ms=seg.end_ms,
                    speaker_id=str(seg.speaker_id or "unknown"),
                )
                for seg in result.segments
            ]
            tr_provider_name = type(transcription_provider).__name__
        elif tr_case.baseline_hypothesis_segments is not None:
            hyp_text = " ".join(str(seg["text"]) for seg in tr_case.baseline_hypothesis_segments)
            hyp_diar = [
                DiarizationSegment(
                    start_ms=int(seg["start_ms"]),
                    end_ms=int(seg["end_ms"]),
                    speaker_id=str(seg["speaker_id"]),
                )
                for seg in tr_case.baseline_hypothesis_segments
            ]
            tr_provider_name = "baseline-embedded"
        else:
            continue

        tr_results.append(
            TranscriptionCaseEvalResult(
                case_id=tr_case.case_id,
                language=tr_case.language,
                provider=tr_provider_name,
                wer=compute_wer(ref_text, hyp_text),
                der=compute_der(ref_diar, hyp_diar),
            )
        )

    now = datetime.now(UTC)
    resolved_run_id = run_id or f"eval-{now.strftime('%Y%m%dT%H%M%SZ')}"
    return EvalReport(
        run_id=resolved_run_id,
        created_at=now.isoformat(),
        provider=provider_name,
        model=model_name,
        prompt_versions=prompt_versions,
        dataset_dir=str(dataset_dir),
        thresholds=active_thresholds,
        document_summary=summarize_document_evals(doc_results, active_thresholds),
        transcription_summary=summarize_transcription_evals(tr_results, active_thresholds),
        document_cases=doc_results,
        transcription_cases=tr_results,
    )
