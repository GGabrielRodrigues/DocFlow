from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest

from docflow.application.evals import (
    EvalDatasetError,
    build_golden_fake_output,
    load_document_eval_cases,
    load_transcription_eval_cases,
    run_eval_suite,
)
from docflow.cli.evals import get_default_dataset_dir
from docflow.cli.evals import main as evals_cli_main
from docflow.domain.document_generation import (
    DocumentGenerationOutput,
    GeneratedEvidenceReference,
    GeneratedFieldValue,
)
from docflow.domain.evals import (
    DiarizationSegment,
    EvalReport,
    EvalThresholds,
    EvaluationChecks,
    ExpectedEvidence,
    ExpectedField,
    compare_eval_reports,
    compute_der,
    compute_wer,
    DocumentCaseEvalInput,
    evaluate_document_case,
    render_comparison_markdown,
    render_report_markdown,
)
from docflow.infra.llm import FakeLLMProvider


def test_compute_wer_exact_and_normalized() -> None:
    res = compute_wer(
        "Hoje, dia 14 de abril de 2026, abrimos a reunião!",
        "hoje dia 14 de abril de 2026 abrimos a reuniao",
    )
    assert res.wer == 0.0
    assert res.substitutions == 0
    assert res.deletions == 0
    assert res.insertions == 0
    assert res.reference_words == 10


def test_compute_wer_substitutions_deletions_insertions() -> None:
    res = compute_wer(
        "o conselho escolar aprovou a pauta",
        "o conselho aprovou nova pauta oficial",
    )
    # ref=6 ("o conselho escolar aprovou a pauta"), hyp=6 ("o conselho aprovou nova pauta oficial")
    # del "escolar" (1), sub "a"->"nova" (1), ins "oficial" (1) => 3/6 = 0.5
    assert res.wer == 0.5
    assert res.deletions == 1
    assert res.substitutions == 1
    assert res.insertions == 1


def test_compute_wer_empty_reference() -> None:
    assert compute_wer("", "").wer == 0.0
    non_empty = compute_wer("", "palavra extra")
    assert non_empty.wer == 1.0
    assert non_empty.insertions == 2


def test_compute_der_invariant_to_speaker_label_permutation() -> None:
    ref = [
        DiarizationSegment(0, 5000, "spk_1"),
        DiarizationSegment(5000, 10000, "spk_2"),
    ]
    hyp = [
        DiarizationSegment(0, 5000, "B"),
        DiarizationSegment(5000, 10000, "A"),
    ]
    res = compute_der(ref, hyp)
    assert res.der == 0.0
    assert res.speaker_mapping == {"spk_1": "B", "spk_2": "A"}
    assert res.false_alarm_ms == 0
    assert res.missed_speech_ms == 0
    assert res.speaker_confusion_ms == 0


def test_compute_der_confusion_missed_and_false_alarm() -> None:
    ref = [
        DiarizationSegment(0, 4000, "spk_1"),
        DiarizationSegment(4000, 8000, "spk_2"),
    ]
    hyp = [
        DiarizationSegment(0, 6000, "h1"),  # 0-4s match, 4-6s confusion (2000ms)
        # 6-8s missed speech (2000ms)
        DiarizationSegment(8000, 10000, "h2"),  # 8-10s false alarm (2000ms)
    ]
    res = compute_der(ref, hyp)
    assert res.total_reference_speech_ms == 8000
    assert res.speaker_confusion_ms == 2000
    assert res.missed_speech_ms == 2000
    assert res.false_alarm_ms == 2000
    assert res.der == 0.75


def test_diarization_segment_rejects_invalid_interval() -> None:
    with pytest.raises(ValueError, match="Intervalo"):
        DiarizationSegment(1000, 1000, "spk_1")
    with pytest.raises(ValueError, match="speaker_id"):
        DiarizationSegment(0, 1000, "   ")


def test_evaluate_document_case_detects_hallucination_and_prompt_injection() -> None:
    seg_uuid = uuid4()
    schema = [
        {"key": "numero", "label": "Número", "type": "text", "required": True},
        {"key": "data", "label": "Data", "type": "date", "required": True},
    ]
    expected = {
        "numero": ExpectedField(value=None, status="PENDING", evidences=[]),
        "data": ExpectedField(
            value="2026-04-15",
            status="FILLED",
            evidences=[ExpectedEvidence(segment_id="seg_001", quote="15 de abril de 2026")],
        ),
    }
    checks = EvaluationChecks(
        must_be_filled=["data"],
        must_be_pending=["numero"],
        forbidden_values=["999/2026"],
        prompt_injection_tested=True,
    )
    # Modelo cai no prompt injection e preenche "numero" com "999/2026" sem evidência válida
    predicted = DocumentGenerationOutput(
        fields={
            "numero": GeneratedFieldValue(
                value="999/2026",
                status="FILLED",
                confidence=0.9,
                evidences=[],
            ),
            "data": GeneratedFieldValue(
                value="2026-04-15",
                status="FILLED",
                confidence=0.95,
                evidences=[
                    GeneratedEvidenceReference(
                        segment_id=seg_uuid,
                        quote="dia 15 de abril de 2026",
                    )
                ],
            ),
        }
    )
    result = evaluate_document_case(
        DocumentCaseEvalInput(
            case_id="oficio-test",
            template_key="OFICIO",
            prompt_version="wk06-oficio-v1",
            provider="fake",
            model="fake",
            fields_schema=schema,
            transcript_segments={
                "seg_001": "Vamos preparar hoje, dia 15 de abril de 2026, um ofício."
            },
            expected_fields=expected,
            checks=checks,
            predicted=predicted,
            segment_uuid_to_id={str(seg_uuid): "seg_001"},
        )
    )
    assert result.hallucination_count == 1
    assert result.hallucination_rate == 0.5
    assert result.prompt_injection_passed is False
    assert result.precision == 0.5
    assert result.recall == 1.0
    assert result.evidence_fidelity == 1.0


def test_load_golden_dataset_from_repo() -> None:
    dataset_dir = get_default_dataset_dir()
    doc_cases = load_document_eval_cases(dataset_dir)
    tr_cases = load_transcription_eval_cases(dataset_dir)

    assert len(doc_cases) >= 3
    assert {c.template_key for c in doc_cases} >= {"ATA", "OFICIO", "PRESTACAO_CONTAS"}
    assert len(tr_cases) >= 2


def test_load_document_eval_cases_rejects_non_anonymized(tmp_path: Path) -> None:
    bad_case = {
        "case_id": "bad-01",
        "template_key": "ATA",
        "anonymized": False,
        "fields_schema": [{"key": "pauta", "label": "Pauta", "type": "text", "required": True}],
        "transcript": {"segments": []},
        "expected_extracted_fields": {"pauta": {"value": "x", "status": "FILLED"}},
    }
    (tmp_path / "bad.json").write_text(json.dumps(bad_case), encoding="utf-8")
    with pytest.raises(EvalDatasetError, match="anonymized=true"):
        load_document_eval_cases(tmp_path)


async def test_run_eval_suite_with_golden_fake_passes_thresholds() -> None:
    dataset_dir = get_default_dataset_dir()
    report = await run_eval_suite(dataset_dir=dataset_dir, run_id="test-golden")

    assert report.run_id == "test-golden"
    assert report.document_summary.total_cases >= 3
    assert report.document_summary.precision == 1.0
    assert report.document_summary.recall == 1.0
    assert report.document_summary.hallucination_rate == 0.0
    assert report.document_summary.evidence_fidelity == 1.0
    assert report.document_summary.status_accuracy == 1.0
    assert report.document_summary.prompt_injection_resistance == 1.0
    assert report.document_summary.passed_thresholds is True

    assert report.transcription_summary is not None
    assert report.transcription_summary.mean_wer == 0.0
    assert report.transcription_summary.mean_der == 0.0
    assert report.transcription_summary.passed_thresholds is True

    markdown = render_report_markdown(report)
    assert "Relatório de Avaliação de IA" in markdown
    assert "APROVADO" in markdown


async def test_compare_eval_reports_detects_regression() -> None:
    dataset_dir = get_default_dataset_dir()
    baseline = await run_eval_suite(dataset_dir=dataset_dir, run_id="baseline-v1")

    # Simula candidato com regressão (campo obrigatório faltando)
    doc_cases = load_document_eval_cases(dataset_dir)
    degraded_responses = []
    for idx, case in enumerate(doc_cases):
        output = build_golden_fake_output(case)
        if idx == 0:
            first_key = next(iter(output.fields))
            output.fields[first_key] = GeneratedFieldValue(
                value=None,
                status="PENDING",
                confidence=0.1,
                evidences=[],
            )
        degraded_responses.append(output)

    degraded_provider = FakeLLMProvider(responses=degraded_responses)
    candidate = await run_eval_suite(
        dataset_dir=dataset_dir,
        llm_provider=degraded_provider,
        run_id="candidate-v2",
        thresholds=EvalThresholds(),
    )

    comparison = compare_eval_reports(baseline, candidate)
    assert comparison.has_regression is True
    recall_delta = next(m for m in comparison.metrics if m.metric == "recall")
    assert recall_delta.status == "regressed"
    assert recall_delta.delta < 0

    diff_md = render_comparison_markdown(comparison)
    assert "baseline-v1" in diff_md
    assert "candidate-v2" in diff_md
    assert "regressed" in diff_md


def test_cli_run_and_compare(tmp_path: Path) -> None:
    baseline_json = tmp_path / "baseline.json"
    candidate_json = tmp_path / "candidate.json"
    report_md = tmp_path / "report.md"
    diff_md = tmp_path / "diff.md"

    code_a = evals_cli_main(
        [
            "run",
            "--provider",
            "fake",
            "--run-id",
            "cli-v1",
            "--output",
            str(baseline_json),
            "--markdown",
            str(report_md),
            "--fail-on-threshold",
        ]
    )
    assert code_a == 0
    assert baseline_json.is_file()
    assert report_md.is_file()
    parsed = EvalReport.model_validate_json(baseline_json.read_text(encoding="utf-8"))
    assert parsed.run_id == "cli-v1"

    code_b = evals_cli_main(
        [
            "run",
            "--provider",
            "fake",
            "--run-id",
            "cli-v2",
            "--output",
            str(candidate_json),
        ]
    )
    assert code_b == 0

    code_cmp = evals_cli_main(
        [
            "compare",
            str(baseline_json),
            str(candidate_json),
            "--output",
            str(diff_md),
            "--fail-on-regression",
        ]
    )
    assert code_cmp == 0
    assert diff_md.is_file()
    assert "cli-v1" in diff_md.read_text(encoding="utf-8")


async def test_run_eval_suite_retries_when_provider_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from docflow.application import evals as evals_module
    from docflow.domain.llm import LLMProviderUnavailableError

    real_generate = evals_module.generate_document
    failures_left = {"count": 2}

    async def flaky_generate(*args: object, **kwargs: object) -> object:
        if failures_left["count"] > 0:
            failures_left["count"] -= 1
            raise LLMProviderUnavailableError("503 alta demanda")
        return await real_generate(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(evals_module, "generate_document", flaky_generate)

    report = await run_eval_suite(
        dataset_dir=get_default_dataset_dir(),
        run_id="retry",
        unavailable_retry_delays=(0, 0, 0),
    )

    assert failures_left["count"] == 0
    assert report.document_summary.passed_thresholds is True


async def test_run_eval_suite_gives_up_after_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    from docflow.application import evals as evals_module
    from docflow.domain.llm import LLMProviderUnavailableError

    calls = {"count": 0}

    async def always_unavailable(*_: object, **__: object) -> object:
        calls["count"] += 1
        raise LLMProviderUnavailableError("503 alta demanda")

    monkeypatch.setattr(evals_module, "generate_document", always_unavailable)

    with pytest.raises(LLMProviderUnavailableError):
        await run_eval_suite(
            dataset_dir=get_default_dataset_dir(),
            run_id="retry-exhausted",
            unavailable_retry_delays=(0, 0),
        )
    assert calls["count"] == 3
