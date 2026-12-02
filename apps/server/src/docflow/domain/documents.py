from __future__ import annotations

from enum import StrEnum


class DocumentStatus(StrEnum):
    DRAFT = "DRAFT"
    IN_VALIDATION = "IN_VALIDATION"
    APPROVED = "APPROVED"
    RETURNED = "RETURNED"


class DocumentNotEditableError(ValueError):
    pass


class DocumentVersionImmutableError(RuntimeError):
    pass


class DocumentTransitionError(ValueError):
    pass


class DocumentSelfReviewForbiddenError(DocumentTransitionError):
    pass


def submit_for_validation(current_status: str) -> DocumentStatus:
    if current_status not in {DocumentStatus.DRAFT, DocumentStatus.RETURNED}:
        raise DocumentTransitionError(
            "Somente documentos em rascunho ou devolvidos podem ser enviados"
        )
    return DocumentStatus.IN_VALIDATION


def approve_document(
    current_status: str,
    *,
    author_id: str,
    reviewer_id: str,
    allow_author_self_approval: bool,
) -> DocumentStatus:
    if current_status != DocumentStatus.IN_VALIDATION:
        raise DocumentTransitionError("Somente documentos em validação podem ser aprovados")
    if author_id == reviewer_id and not allow_author_self_approval:
        raise DocumentSelfReviewForbiddenError("O autor não pode validar o próprio documento")
    return DocumentStatus.APPROVED


def return_document(
    current_status: str,
    justification: str,
    *,
    author_id: str,
    reviewer_id: str,
    allow_author_self_approval: bool,
) -> DocumentStatus:
    if current_status != DocumentStatus.IN_VALIDATION:
        raise DocumentTransitionError("Somente documentos em validação podem ser devolvidos")
    if author_id == reviewer_id and not allow_author_self_approval:
        raise DocumentSelfReviewForbiddenError("O autor não pode validar o próprio documento")
    if not justification.strip():
        raise DocumentTransitionError("A devolução exige uma justificativa")
    return DocumentStatus.RETURNED


def missing_required_fields(
    fields_schema: list[dict[str, object]],
    extracted_fields: dict[str, object],
) -> list[str]:
    missing: list[str] = []
    for field in fields_schema:
        if field.get("required") is not True:
            continue
        key = field.get("key")
        if not isinstance(key, str):
            continue
        result = extracted_fields.get(key)
        if (
            not isinstance(result, dict)
            or result.get("status") != "FILLED"
            or result.get("value") is None
        ):
            missing.append(key)
    return missing


def status_for_new_version(current_status: str) -> DocumentStatus:
    if current_status == DocumentStatus.IN_VALIDATION:
        raise DocumentNotEditableError(
            "Um documento em validação não pode ser editado até a decisão do validador"
        )
    if current_status not in {
        DocumentStatus.DRAFT,
        DocumentStatus.APPROVED,
        DocumentStatus.RETURNED,
    }:
        raise DocumentNotEditableError("O estado atual não permite criar uma nova versão")
    return DocumentStatus.DRAFT
