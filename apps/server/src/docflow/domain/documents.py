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

