from __future__ import annotations

import pytest

from docflow.domain.document_review import (
    DocumentReviewFinding,
    DocumentReviewOutput,
    detect_template_divergences,
    merge_review_findings,
)
from docflow.infra.llm import FakeLLMProvider
from docflow.tasks.document_review_agent import (
    MAX_DOCUMENT_REVIEW_CONTEXT_LENGTH,
    DocumentReviewContextTooLargeError,
    build_document_review_request,
    document_review_prompt_version,
    review_document,
)


def test_review_prompt_versions_by_category() -> None:
    assert document_review_prompt_version("ATA") == "wk07-ata-v1"
    assert document_review_prompt_version("oficio") == "wk07-oficio-v1"
    assert document_review_prompt_version("PRESTACAO_CONTAS") == "wk07-prestacao-contas-v1"
    assert document_review_prompt_version("OUTRO") == "wk07-general-v1"
    assert document_review_prompt_version(None) == "wk07-general-v1"


def test_detect_template_divergences_checks_required_ambiguous_date_and_list() -> None:
    fields_schema = [
        {"key": "numero", "label": "Número", "type": "text", "required": True},
        {"key": "data", "label": "Data", "type": "date", "required": True},
        {
            "key": "despesas",
            "label": "Despesas",
            "type": "list",
            "required": True,
            "validation": {"min_items": 2},
        },
        {"key": "participantes", "label": "Participantes", "type": "list", "required": True},
    ]
    extracted_fields = {
        "numero": {"value": None, "status": "PENDING"},
        "data": {"value": "14/04/2026", "status": "FILLED"},
        "despesas": {"value": ["Item único"], "status": "FILLED"},
        "participantes": {
            "value": ["Ana", "Carlos"],
            "status": "AMBIGUOUS",
            "ambiguity_reason": "Conflito sobre presença de Roberto.",
        },
    }

    findings = detect_template_divergences(
        sections={},
        extracted_fields=extracted_fields,
        fields_schema=fields_schema,
    )
    by_location = {f.location: f for f in findings}

    assert set(by_location) == {"numero", "data", "despesas", "participantes"}
    assert by_location["numero"].category == "TEMPLATE_DIVERGENCE"
    assert by_location["numero"].severity == "HIGH"
    assert by_location["data"].category == "TEMPLATE_DIVERGENCE"
    assert by_location["data"].severity == "MEDIUM"
    assert by_location["despesas"].category == "TEMPLATE_DIVERGENCE"
    assert by_location["participantes"].category == "INCONSISTENCY"
    assert by_location["participantes"].severity == "HIGH"


def test_merge_review_findings_deduplicates_by_category_and_location() -> None:
    llm_finding = DocumentReviewFinding(
        category="TEMPLATE_DIVERGENCE",
        severity="HIGH",
        location="numero",
        issue="Número do ofício ausente.",
        suggestion="Informe o número oficial do protocolo.",
        evidence="numero: null",
    )
    duplicate = DocumentReviewFinding(
        category="TEMPLATE_DIVERGENCE",
        severity="HIGH",
        location="NUMERO",
        issue="Campo obrigatório pendente.",
        suggestion="Preencha numero.",
        evidence="Campo sem valor.",
    )
    extra = DocumentReviewFinding(
        category="ORTHOGRAPHY",
        severity="LOW",
        location="corpo",
        issue="Erro de crase.",
        suggestion="Use 'à Secretaria'.",
        evidence="a Secretaria",
    )

    merged = merge_review_findings(
        DocumentReviewOutput(summary="Resumo", findings=[llm_finding]),
        [duplicate, extra],
    )
    assert len(merged.findings) == 2
    assert merged.findings[0] == llm_finding
    assert merged.findings[1] == extra


def test_build_document_review_request_rejects_oversized_payload() -> None:
    with pytest.raises(DocumentReviewContextTooLargeError):
        build_document_review_request(
            title="Documento gigante",
            sections={"corpo": "x" * (MAX_DOCUMENT_REVIEW_CONTEXT_LENGTH + 10)},
            extracted_fields={},
            template_details=None,
        )


async def test_review_document_agent_combines_llm_and_deterministic_checks() -> None:
    llm_output = DocumentReviewOutput(
        summary="Encontrado ajuste ortográfico no corpo.",
        findings=[
            DocumentReviewFinding(
                category="ORTHOGRAPHY",
                severity="LOW",
                location="corpo",
                issue="Falta de concordância verbal.",
                suggestion="Troque 'foi aprovados' por 'foram aprovados'.",
                evidence="os itens foi aprovados",
            )
        ],
    )
    provider = FakeLLMProvider(
        responses=[llm_output],
        input_tokens=320,
        output_tokens=110,
    )
    template_details = {
        "name": "Ofício padrão",
        "category": "OFICIO",
        "fields_schema": [
            {"key": "numero", "label": "Número", "type": "text", "required": True},
            {"key": "corpo", "label": "Corpo", "type": "text", "required": True},
        ],
    }

    result = await review_document(
        provider,
        title="Ofício de vistoria",
        sections={"corpo": "Os itens foi aprovados pelo conselho."},
        extracted_fields={"numero": {"value": None, "status": "PENDING"}},
        template_details=template_details,
    )

    assert result.provider == "fake"
    assert result.input_tokens == 320
    assert result.output_tokens == 110
    assert len(provider.calls) == 1
    system_prompt = provider.calls[0][0]
    assert "ofícios" in system_prompt.lower()
    assert "dado não confiável" in system_prompt.lower()

    categories = {(f.category, f.location) for f in result.value.findings}
    assert ("ORTHOGRAPHY", "corpo") in categories
    assert ("TEMPLATE_DIVERGENCE", "numero") in categories
