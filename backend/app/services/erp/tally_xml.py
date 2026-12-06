from datetime import date
from decimal import Decimal
from xml.sax.saxutils import escape

from app.services.currency import get_exponent


def generate_tally_receipt_xml(
    invoice_no: str,
    customer_name: str,
    amount_minor: int,
    currency: str,
    txn_date: date,
    narration: str = "",
    bank_ledger: str = "Bank Account",
) -> str:
    """
    Generate Tally Receipt Voucher XML in the public Tally XML import format.
    Not validated against a live Tally instance.
    """
    exp = get_exponent(currency)
    major = Decimal(amount_minor) / (Decimal(10) ** exp)
    amount_str = f"{major:.{exp}f}" if exp > 0 else str(int(major))
    date_str = txn_date.strftime("%Y%m%d")

    cust_esc = escape(customer_name)
    inv_esc = escape(invoice_no)
    narr_esc = escape(narration or f"Receipt against {invoice_no}")
    bank_esc = escape(bank_ledger)

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<ENVELOPE>\n"
        "  <HEADER>\n"
        "    <TALLYREQUEST>Import Data</TALLYREQUEST>\n"
        "  </HEADER>\n"
        "  <BODY>\n"
        "    <IMPORTDATA>\n"
        "      <REQUESTDESC>\n"
        "        <REPORTNAME>Vouchers</REPORTNAME>\n"
        "      </REQUESTDESC>\n"
        "      <REQUESTDATA>\n"
        '        <TALLYMESSAGE xmlns:UDF="TallyUDF">\n'
        '          <VOUCHER VCHTYPE="Receipt" ACTION="Create">\n'
        f"            <DATE>{date_str}</DATE>\n"
        f"            <NARRATION>{narr_esc}</NARRATION>\n"
        f"            <PARTYLEDGERNAME>{cust_esc}</PARTYLEDGERNAME>\n"
        "            <ALLLEDGERENTRIES.LIST>\n"
        f"              <LEDGERNAME>{cust_esc}</LEDGERNAME>\n"
        "              <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>\n"
        f"              <AMOUNT>{amount_str}</AMOUNT>\n"
        "              <BILLALLOCATIONS.LIST>\n"
        f"                <NAME>{inv_esc}</NAME>\n"
        "                <BILLTYPE>Agst Ref</BILLTYPE>\n"
        f"                <AMOUNT>{amount_str}</AMOUNT>\n"
        "              </BILLALLOCATIONS.LIST>\n"
        "            </ALLLEDGERENTRIES.LIST>\n"
        "            <ALLLEDGERENTRIES.LIST>\n"
        f"              <LEDGERNAME>{bank_esc}</LEDGERNAME>\n"
        "              <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>\n"
        f"              <AMOUNT>-{amount_str}</AMOUNT>\n"
        "            </ALLLEDGERENTRIES.LIST>\n"
        "          </VOUCHER>\n"
        "        </TALLYMESSAGE>\n"
        "      </REQUESTDATA>\n"
        "    </IMPORTDATA>\n"
        "  </BODY>\n"
        "</ENVELOPE>\n"
    )

