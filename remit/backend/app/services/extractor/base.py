from typing import Protocol

from pydantic import BaseModel, Field


class ExtractionResult(BaseModel):
    invoice_refs: list[str] = Field(default_factory=list)
    payer_hint: str | None = None
    used_llm: bool = False


class RemittanceExtractor(Protocol):
    def extract(self, note: str, known_invoice_nos: set[str]) -> ExtractionResult: ...

