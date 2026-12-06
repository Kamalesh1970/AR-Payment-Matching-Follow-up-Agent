# Integrations

## Status Matrix

| Integration | Status | Notes |
| --- | --- | --- |
| `MockBankFeedProvider` (`mock_bank`) | Working (Local/Test) | Tested with signed webhooks and `scripts/simulate_bank_feed.py` |
| `AccountAggregatorProvider` (`aa_mock`) | Assumed Schema Adapter | Mapped to an assumed AA FI-notification JSON schema; **not certified or tested against a live AA/FIP** |
| `LocalFileErpConnector` (`local_file`) | Working (Local/Test) | Reads `customers.json`/`invoices.json` from inbox, writes receipt JSON + XML to outbox |
| `TallyXmlExporter` | Generated Format | Generates Tally Receipt Voucher XML from public format; **not tested against a live Tally instance** |
| `ZohoBooksConnector` | Interface Skeleton | Raises `NotImplementedError`; requires live OAuth credentials |
| `NetSuiteConnector` | Interface Skeleton | Raises `NotImplementedError`; requires live TBA / OAuth 2.0 credentials |

## Account Aggregator Assumed Schema (`aa_mock`)

Assumed payload structure:
```json
{
  "fipId": "DEMO-FIP",
  "accounts": [
    {
      "maskedAccNumber": "ICICI-3310",
      "transactions": [
        {
          "txnId": "AA-TXN-1",
          "amount": "110000",
          "currency": "INR",
          "narration": "INV-2001 and INV-2002",
          "counterparty": "Sunrise Retail",
          "valueDate": "2026-12-06",
          "type": "CREDIT"
        }
      ]
    }
  ]
}
```

## ERP OAuth Scopes & Field Mappings

### Zoho Books
- **OAuth Scopes**: `ZohoBooks.invoices.READ`, `ZohoBooks.contacts.READ`, `ZohoBooks.customerpayments.CREATE`
- **Mapping**: `invoice_id -> external_id`, `invoice_number -> invoice_no`, `total -> amount_minor`, `currency_code -> currency`, `CustomerPayment -> post_receipt`.

### Oracle NetSuite
- **Permissions**: `Transactions (CustomerPayment: Create, Invoice: View)`, `Lists (Customers: View)`
- **Mapping**: `internalId -> external_id`, `tranId -> invoice_no`, `total -> amount_minor`, `currency.refName -> currency`, `customerPayment -> post_receipt`.

