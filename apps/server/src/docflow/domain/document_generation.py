from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

GeneratedFieldStatus = Literal["FILLED", "PENDING", "AMBIGUOUS"]


class GeneratedEvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    segment_id: UUID
    quote: str = Field(min_length=1, max_length=2000)


class GeneratedFieldValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: str | list[str] | None = None
    status: GeneratedFieldStatus
    confidence: float = Field(default=0, ge=0, le=1)
    evidences: list[GeneratedEvidenceReference] = Field(default_factory=list)
    missing_reason: str | None = Field(default=None, max_length=2000)
    ambiguity_reason: str | None = Field(default=None, max_length=2000)


class DocumentGenerationOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fields: dict[str, GeneratedFieldValue]
