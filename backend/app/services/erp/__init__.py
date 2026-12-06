from app.config import Settings
from app.services.erp.base import ErpConnector
from app.services.erp.local_file import LocalFileErpConnector


def get_erp_connector(settings: Settings) -> ErpConnector:
    return LocalFileErpConnector(
        inbox_dir=settings.erp_inbox_dir, outbox_dir=settings.erp_outbox_dir
    )

