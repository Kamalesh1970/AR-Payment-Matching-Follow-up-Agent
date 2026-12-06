from dataclasses import dataclass

from app.config import Settings


@dataclass
class VarianceAnalysis:
    variance_paise: int
    variance_type: str  # EXACT | SHORT | EXCESS
    reason: str
    pct_of_matched: float


def classify_variance(
    payment_paise: int,
    matched_total_paise: int,
    settings: Settings,
    is_cross_currency: bool = False,
) -> VarianceAnalysis:
    variance_paise = payment_paise - matched_total_paise
    pct = (abs(variance_paise) / matched_total_paise * 100.0) if matched_total_paise > 0 else 0.0

    if variance_paise == 0:
        return VarianceAnalysis(
            variance_paise=0,
            variance_type="EXACT",
            reason="Exact amount match",
            pct_of_matched=0.0,
        )

    abs_var = abs(variance_paise)
    v_type = "SHORT" if variance_paise < 0 else "EXCESS"

    if is_cross_currency and abs_var <= settings.fx_rounding_max_minor:
        return VarianceAnalysis(
            variance_paise=variance_paise,
            variance_type=v_type,
            reason="FX rounding",
            pct_of_matched=round(pct, 2),
        )

    if abs_var <= settings.rounding_max_paise:
        return VarianceAnalysis(
            variance_paise=variance_paise,
            variance_type=v_type,
            reason="Minor rounding difference",
            pct_of_matched=round(pct, 2),
        )

    if v_type == "SHORT" and matched_total_paise > 0:
        ratio = abs_var / matched_total_paise
        for rate in settings.tds_rates_pct:
            if abs(ratio - (rate / 100.0)) <= settings.tds_tolerance_pct:
                return VarianceAnalysis(
                    variance_paise=variance_paise,
                    variance_type="SHORT",
                    reason=f"Possible {int(rate)}% TDS deduction",
                    pct_of_matched=round(pct, 2),
                )
        for disc in settings.early_discount_rates_pct:
            if abs(ratio - (disc / 100.0)) <= settings.tds_tolerance_pct:
                return VarianceAnalysis(
                    variance_paise=variance_paise,
                    variance_type="SHORT",
                    reason=f"Possible {int(disc)}% early-payment discount",
                    pct_of_matched=round(pct, 2),
                )
        if abs_var <= settings.bank_charge_max_paise:
            return VarianceAnalysis(
                variance_paise=variance_paise,
                variance_type="SHORT",
                reason="Possible bank charge",
                pct_of_matched=round(pct, 2),
            )
        return VarianceAnalysis(
            variance_paise=variance_paise,
            variance_type="SHORT",
            reason="Unexplained short payment",
            pct_of_matched=round(pct, 2),
        )

    return VarianceAnalysis(
        variance_paise=variance_paise,
        variance_type="EXCESS",
        reason="Excess payment (credit to customer balance)",
        pct_of_matched=round(pct, 2),
    )
