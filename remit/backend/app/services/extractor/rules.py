from app.services.extractor.base import ExtractionResult
from app.services.normalizer import extract_invoice_refs, normalize_text


class RuleBasedExtractor:
    def extract(self, note: str, known_invoice_nos: set[str]) -> ExtractionResult:
        cleaned = normalize_text(note)
        raw_refs = extract_invoice_refs(cleaned)
        # Keep all extracted refs; downstream scorer distinguishes known vs unknown
        return ExtractionResult(invoice_refs=raw_refs, payer_hint=None, used_llm=False)

