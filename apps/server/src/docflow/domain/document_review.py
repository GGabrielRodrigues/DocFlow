from __future__ import annotations

import re
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ReviewFindingCategory = Literal["INCONSISTENCY", "ORTHOGRAPHY", "TEMPLATE_DIVERGENCE"]
ReviewFindingSeverity = Literal["LOW", "MEDIUM", "HIGH"]

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class DocumentReviewFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: ReviewFindingCategory
    severity: ReviewFindingSeverity
    location: str = Field(min_length=1, max_length=255)
    issue: str = Field(min_length=1, max_length=2000)
    suggestion: str = Field(min_length=1, max_length=2000)
    evidence: str = Field(min_length=1, max_length=2000)


class DocumentReviewOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(max_length=4000)
    findings: list[DocumentReviewFinding] = Field(max_length=100)


def detect_template_divergences(
    *,
    sections: dict[str, str],
    extracted_fields: dict[str, Any],
    fields_schema: list[dict[str, Any]] | None,
) -> list[DocumentReviewFinding]:
    """Executa verificações determinísticas de aderência ao modelo e consistência (WK-07 / RF-22)."""
    findings: list[DocumentReviewFinding] = []
    if not fields_schema:
        return findings

    for field_spec in fields_schema:
        key = str(field_spec.get("key", "")).strip()
        if not key:
            continue
        label = str(field_spec.get("label") or key)
        field_type = str(field_spec.get("type", "text"))
        required = bool(field_spec.get("required", False))
        validation = field_spec.get("validation")
        rules = validation if isinstance(validation, dict) else {}

        raw_entry = extracted_fields.get(key)
        entry_status: str | None = None
        entry_value: Any = None
        if isinstance(raw_entry, dict):
            entry_status = str(raw_entry.get("status", "")).upper() or None
            entry_value = raw_entry.get("value")
        elif raw_entry is not None:
            entry_value = raw_entry

        section_text = sections.get(key, "").strip()

        if entry_status == "AMBIGUOUS":
            reason = (
                str(raw_entry.get("ambiguity_reason") or "").strip()
                if isinstance(raw_entry, dict)
                else ""
            )
            findings.append(
                DocumentReviewFinding(
                    category="INCONSISTENCY",
                    severity="HIGH",
                    location=key,
                    issue=f"O campo '{label}' apresenta ambiguidade ou conflito factual.",
                    suggestion=(
                        f"Revise e confirme o valor definitivo de '{label}' antes da aprovação."
                    ),
                    evidence=reason or f"Campo '{key}' marcado como AMBIGUOUS.",
                )
            )
            continue

        is_empty = entry_value in (None, "", []) and not section_text
        if required and (entry_status == "PENDING" or is_empty):
            findings.append(
                DocumentReviewFinding(
                    category="TEMPLATE_DIVERGENCE",
                    severity="HIGH",
                    location=key,
                    issue=f"Campo obrigatório '{label}' está pendente ou ausente.",
                    suggestion=f"Preencha o campo obrigatório '{label}' conforme o modelo.",
                    evidence=f"Campo obrigatório '{key}' sem valor preenchido.",
                )
            )
            continue

        if entry_value in (None, "", []):
            continue

        if field_type == "date":
            date_str = str(entry_value).strip()
            valid_iso = bool(_ISO_DATE_RE.fullmatch(date_str))
            if valid_iso:
                try:
                    date.fromisoformat(date_str)
                except ValueError:
                    valid_iso = False
            if not valid_iso:
                findings.append(
                    DocumentReviewFinding(
                        category="TEMPLATE_DIVERGENCE",
                        severity="MEDIUM",
                        location=key,
                        issue=f"O campo de data '{label}' não está no formato ISO YYYY-MM-DD.",
                        suggestion=f"Converta o valor de '{label}' para o formato YYYY-MM-DD.",
                        evidence=date_str[:200],
                    )
                )

        if field_type == "list":
            items = entry_value if isinstance(entry_value, list) else [entry_value]
            min_items = rules.get("min_items")
            if isinstance(min_items, int) and len(items) < min_items:
                findings.append(
                    DocumentReviewFinding(
                        category="TEMPLATE_DIVERGENCE",
                        severity="MEDIUM",
                        location=key,
                        issue=(
                            f"O campo '{label}' possui {len(items)} item(ns), abaixo do mínimo "
                            f"de {min_items} exigido pelo modelo."
                        ),
                        suggestion=f"Adicione ao menos {min_items} item(ns) em '{label}'.",
                        evidence=f"Total atual em '{key}': {len(items)}.",
                    )
                )

    return findings


def merge_review_findings(
    llm_output: DocumentReviewOutput,
    deterministic_findings: list[DocumentReviewFinding],
) -> DocumentReviewOutput:
    """Combina sugestões do LLM com achados determinísticos sem duplicar (category, location)."""
    seen = {(item.category, item.location.strip().lower()) for item in llm_output.findings}
    merged = list(llm_output.findings)
    for finding in deterministic_findings:
        key = (finding.category, finding.location.strip().lower())
        if key not in seen and len(merged) < 100:
            merged.append(finding)
            seen.add(key)

    summary = llm_output.summary
    if not summary.strip() and merged:
        summary = f"Revisão concluída com {len(merged)} apontamento(s) estruturado(s)."
    return DocumentReviewOutput(summary=summary, findings=merged)
