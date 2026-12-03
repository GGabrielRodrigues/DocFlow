from __future__ import annotations

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

GeneratedFieldStatus = Literal["FILLED", "PENDING", "AMBIGUOUS"]

# Seções não podem ficar vazias: um campo sem valor guarda na seção um marcador
# `[PENDING: motivo]`. Ele é interno e nunca deve aparecer para o usuário nem na exportação.
_FIELD_PLACEHOLDER = re.compile(r"\A\[(?:PENDING|AMBIGUOUS):.*\]\Z", re.DOTALL)


def field_placeholder_section(status: str, reason: str) -> str:
    return f"[{status}: {reason}]"


def is_field_placeholder_section(content: str) -> bool:
    return _FIELD_PLACEHOLDER.fullmatch(content.strip()) is not None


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
