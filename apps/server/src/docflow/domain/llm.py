from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel


class LLMProviderError(RuntimeError):
    pass


class LLMProviderUnavailableError(LLMProviderError):
    pass


class LLMProviderResponseError(LLMProviderError):
    pass


@dataclass(frozen=True, slots=True)
class LLMGenerationResult[T: BaseModel]:
    value: T
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    attempts: int

