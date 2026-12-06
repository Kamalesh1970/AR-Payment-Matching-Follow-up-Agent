from app.config import Settings
from app.services.extractor.base import RemittanceExtractor
from app.services.extractor.llm import AnthropicExtractor
from app.services.extractor.rules import RuleBasedExtractor


def get_extractor(settings: Settings) -> RemittanceExtractor:
    if settings.anthropic_api_key.strip():
        return AnthropicExtractor(api_key=settings.anthropic_api_key.strip())
    return RuleBasedExtractor()


__all__ = ["RemittanceExtractor", "RuleBasedExtractor", "AnthropicExtractor", "get_extractor"]

