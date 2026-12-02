import pytest

from docflow.domain.documents import (
    DocumentNotEditableError,
    DocumentStatus,
    status_for_new_version,
)


@pytest.mark.parametrize(
    "current_status",
    [DocumentStatus.DRAFT, DocumentStatus.APPROVED, DocumentStatus.RETURNED],
)
def test_editing_creates_a_draft_version(current_status: DocumentStatus) -> None:
    assert status_for_new_version(current_status) == DocumentStatus.DRAFT


def test_document_in_validation_cannot_be_edited() -> None:
    with pytest.raises(DocumentNotEditableError, match="em validação"):
        status_for_new_version(DocumentStatus.IN_VALIDATION)
