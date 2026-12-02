import pytest

from docflow.domain.documents import (
    DocumentSelfReviewForbiddenError,
    DocumentStatus,
    DocumentTransitionError,
    approve_document,
    missing_required_fields,
    return_document,
    submit_for_validation,
)


@pytest.mark.parametrize(
    ("current_status", "expected_status"),
    [
        (DocumentStatus.DRAFT, DocumentStatus.IN_VALIDATION),
        (DocumentStatus.RETURNED, DocumentStatus.IN_VALIDATION),
    ],
)
def test_submission_accepts_draft_and_returned_documents(
    current_status: DocumentStatus,
    expected_status: DocumentStatus,
) -> None:
    assert submit_for_validation(current_status) is expected_status


@pytest.mark.parametrize(
    "current_status",
    [DocumentStatus.IN_VALIDATION, DocumentStatus.APPROVED],
)
def test_submission_rejects_invalid_source_status(current_status: DocumentStatus) -> None:
    with pytest.raises(DocumentTransitionError):
        submit_for_validation(current_status)


def test_author_cannot_review_without_institution_override() -> None:
    with pytest.raises(DocumentSelfReviewForbiddenError):
        approve_document(
            DocumentStatus.IN_VALIDATION,
            author_id="author",
            reviewer_id="author",
            allow_author_self_approval=False,
        )
    with pytest.raises(DocumentSelfReviewForbiddenError):
        return_document(
            DocumentStatus.IN_VALIDATION,
            "Revisar o documento",
            author_id="author",
            reviewer_id="author",
            allow_author_self_approval=False,
        )


def test_self_approval_requires_validation_state_and_respects_policy() -> None:
    assert (
        approve_document(
            DocumentStatus.IN_VALIDATION,
            author_id="author",
            reviewer_id="author",
            allow_author_self_approval=True,
        )
        is DocumentStatus.APPROVED
    )
    with pytest.raises(DocumentTransitionError):
        approve_document(
            DocumentStatus.DRAFT,
            author_id="author",
            reviewer_id="reviewer",
            allow_author_self_approval=False,
        )
    assert (
        return_document(
            DocumentStatus.IN_VALIDATION,
            "Revisar o documento",
            author_id="author",
            reviewer_id="author",
            allow_author_self_approval=True,
        )
        is DocumentStatus.RETURNED
    )


def test_return_requires_nonblank_justification_and_validation_state() -> None:
    assert (
        return_document(
            DocumentStatus.IN_VALIDATION,
            "  Revisar a data  ",
            author_id="author",
            reviewer_id="reviewer",
            allow_author_self_approval=False,
        )
        is DocumentStatus.RETURNED
    )
    with pytest.raises(DocumentTransitionError, match="justificativa"):
        return_document(
            DocumentStatus.IN_VALIDATION,
            "  ",
            author_id="author",
            reviewer_id="reviewer",
            allow_author_self_approval=False,
        )
    with pytest.raises(DocumentTransitionError):
        return_document(
            DocumentStatus.DRAFT,
            "Revisar a data",
            author_id="author",
            reviewer_id="reviewer",
            allow_author_self_approval=False,
        )


def test_required_fields_block_approval_until_filled() -> None:
    schema = [
        {"key": "missing", "required": True},
        {"key": "pending", "required": True},
        {"key": "ambiguous", "required": True},
        {"key": "complete", "required": True},
        {"key": "optional", "required": False},
    ]
    extracted_fields = {
        "pending": {"value": None, "status": "PENDING"},
        "ambiguous": {"value": None, "status": "AMBIGUOUS"},
        "complete": {"value": "2026-01-02", "status": "FILLED"},
        "optional": {"value": None, "status": "PENDING"},
    }

    assert missing_required_fields(schema, extracted_fields) == [
        "missing",
        "pending",
        "ambiguous",
    ]
