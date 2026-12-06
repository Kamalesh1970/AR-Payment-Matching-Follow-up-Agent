import xml.etree.ElementTree as ET
from datetime import date

from app.services.erp.tally_xml import generate_tally_receipt_xml


def test_tally_receipt_xml_golden_structure() -> None:
    xml_str = generate_tally_receipt_xml(
        invoice_no="INV-1041",
        customer_name="ABC Traders & Co",
        amount_minor=6_000_000,
        currency="INR",
        txn_date=date(2026, 12, 5),
        narration="UTR-1001 inv pmt",
    )
    root = ET.fromstring(xml_str)
    assert root.tag == "ENVELOPE"
    voucher = root.find(".//VOUCHER")
    assert voucher is not None
    assert voucher.attrib["VCHTYPE"] == "Receipt"
    assert voucher.findtext("DATE") == "20261205"
    assert voucher.findtext("PARTYLEDGERNAME") == "ABC Traders & Co"
    bill_name = voucher.findtext(".//BILLALLOCATIONS.LIST/NAME")
    assert bill_name == "INV-1041"
    amt = voucher.findtext(".//BILLALLOCATIONS.LIST/AMOUNT")
    assert amt == "60000.00"

