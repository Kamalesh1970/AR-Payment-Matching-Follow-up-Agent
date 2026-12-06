from app.exceptions import NotFoundError
from app.services.feeds.aa_provider import AccountAggregatorProvider
from app.services.feeds.base import BankFeedProvider
from app.services.feeds.mock_provider import MockBankFeedProvider

_PROVIDERS: dict[str, BankFeedProvider] = {
    "mock_bank": MockBankFeedProvider(),
    "aa_mock": AccountAggregatorProvider(),
}


def get_feed_provider(provider_id: str) -> BankFeedProvider:
    prov = _PROVIDERS.get(provider_id)
    if prov is None:
        raise NotFoundError("BankFeedProvider", provider_id)
    return prov

