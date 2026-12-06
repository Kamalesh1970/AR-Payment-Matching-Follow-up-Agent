# Matching Algorithm

## Pipeline

1. **Normalize & Extract**: Clean control characters, truncate notes to `max_note_length` (1000), and extract invoice references (`INV-1041`, `inv 1041`, `invoice no. 1041`, `INV/1041`). An optional LLM extractor activates only when `ANTHROPIC_API_KEY` is set; all extracted references are validated against real invoice numbers in the database.
2. **Identify Customer**: Exact match on `payer_account` first, then `rapidfuzz.fuzz.token_sort_ratio` against customer names and learned aliases (threshold `60.0`). If the top two customers are within `5.0` points, the customer is marked ambiguous.
3. **Select Candidates**: Scope to `open` and `partial` invoices of the matched customer. If unknown or ambiguous, widen to all open invoices capped at `max_candidates` (30).
4. **Subset-Sum Solver**: Find invoice combinations whose outstanding integer paise total is within `max(₹100, 5% of payment)`. Uses exact `itertools.combinations` (up to size 6) for `<= 15` candidates and bucketed integer DP (`₹1` buckets) for larger sets. Falls back to the oldest overdue invoice when payment is smaller than every open invoice.
5. **Weighted Scoring**:
   - `reference_match` (`0.35`): fraction of subset invoices referenced in the note
   - `amount_fit` (`0.35`): `1 - abs(variance) / matched_total`
   - `payer_similarity` (`0.15`): normalized fuzzy score (`0` if widened)
   - `date_history` (`0.15`): overdue urgency (`0.65..1.0` for overdue; penalized if payment predates issue date or is future-dated)
   - **Ambiguity penalty**: if top 2 alternatives are within `0.05`, cap top confidence below `0.90` (`REVIEW`).
6. **Variance Classification**: `variance = payment - matched_total`. Classifies `EXACT`, `SHORT` (checks `1%`, `2%`, `10%` TDS, `5%` early discount, bank charge `<= ₹1,000`, rounding `<= ₹10`, or unexplained), and `EXCESS` (credited to customer balance).
7. **Routing**: `>= 0.90` -> `HIGH`, `0.60–0.89` -> `REVIEW`, `< 0.60` -> `UNCLEAR` (routed to `unapplied`).

## Worked Example: Headline Scenario

- **Bank Credit**: `₹1,45,000` (`14,500,000` paise) from `"ABC TRDRS"`, note `"inv pmt oct"`
- **Customer Match**: `"ABC TRDRS"` matches `"ABC Traders"` alias (`1.00`)
- **Candidates**: `INV-1041` (₹60,000, 25d overdue), `INV-1047` (₹50,000, 12d overdue), `INV-1052` (₹40,000, 4d overdue)
- **Subset Total**: `₹1,50,000` (`variance = -₹5,000`, `3.33%` SHORT -> `"Unexplained short payment"`)
- **Score**: `0.35*0 + 0.35*0.9667 + 0.15*1.0 + 0.15*0.81 = 0.61` -> **`REVIEW`**

