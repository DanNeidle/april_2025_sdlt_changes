# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import json
from pathlib import Path


OUT = Path("code/outputs")


OLD_STANDARD = [
    (250_000, 0.00),
    (925_000, 0.05),
    (1_500_000, 0.10),
    (None, 0.12),
]

NEW_STANDARD = [
    (125_000, 0.00),
    (250_000, 0.02),
    (925_000, 0.05),
    (1_500_000, 0.10),
    (None, 0.12),
]


def band_tax(price: int, bands: list[tuple[int | None, float]]) -> float:
    tax = 0.0
    lower = 0
    for upper, rate in bands:
        taxable_upper = price if upper is None else min(price, upper)
        if taxable_upper > lower:
            tax += (taxable_upper - lower) * rate
        lower = taxable_upper
        if upper is None or price <= upper:
            break
    return tax


def old_standard(price: int) -> float:
    return band_tax(price, OLD_STANDARD)


def new_standard(price: int) -> float:
    return band_tax(price, NEW_STANDARD)


def old_ftb(price: int) -> float:
    if price <= 625_000:
        return band_tax(price, [(425_000, 0.00), (625_000, 0.05)])
    return old_standard(price)


def new_ftb(price: int) -> float:
    if price <= 500_000:
        return band_tax(price, [(300_000, 0.00), (500_000, 0.05)])
    return new_standard(price)


def transaction_elasticity(price: int) -> float:
    # Updated OBR/HMRC-informed year 1 residential SDLT transaction semi-elasticities.
    if price < 250_000:
        return -7.0
    if price <= 1_000_000:
        return -5.0
    return -6.0


def total_elasticity(price: int) -> float:
    # Includes price response as well as transaction response.
    if price < 250_000:
        return -8.5
    if price <= 1_000_000:
        return -6.0
    return -7.0


def predicted_change(price: int, old_tax: float, new_tax: float, elasticity: float) -> float:
    old_etr = old_tax / price * 100
    new_etr = new_tax / price * 100
    delta_pp = new_etr - old_etr
    return elasticity * delta_pp


def make_rows(prices: list[int], buyer_type: str) -> list[dict[str, float | int | str]]:
    rows = []
    old_calc = old_standard if buyer_type == "standard" else old_ftb
    new_calc = new_standard if buyer_type == "standard" else new_ftb
    for price in prices:
        old_tax = old_calc(price)
        new_tax = new_calc(price)
        delta_pp = (new_tax - old_tax) / price * 100
        tx_elasticity = transaction_elasticity(price)
        tot_elasticity = total_elasticity(price)
        rows.append(
            {
                "buyer_type": buyer_type,
                "price": price,
                "old_tax": old_tax,
                "new_tax": new_tax,
                "tax_change": new_tax - old_tax,
                "old_effective_tax_rate_pct": old_tax / price * 100,
                "new_effective_tax_rate_pct": new_tax / price * 100,
                "effective_tax_rate_change_pp": delta_pp,
                "transaction_semi_elasticity": tx_elasticity,
                "predicted_transaction_change_pct": tx_elasticity * delta_pp,
                "total_semi_elasticity": tot_elasticity,
                "predicted_transaction_plus_price_change_pct": tot_elasticity * delta_pp,
            }
        )
    return rows


def fmt_money(value: float) -> str:
    return f"GBP{value:,.0f}"


def fmt_pct(value: float) -> str:
    return f"{value:.2f}%"


def fmt_pp(value: float) -> str:
    return f"{value:.2f} pp"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    prices = [200_000, 250_000, 300_000, 425_000, 500_000, 625_000, 750_000, 1_000_000, 1_500_000]
    rows = make_rows(prices, "standard") + make_rows(prices, "first_time_buyer")
    ready_reckoner = [
        {
            "illustrative_change": "Raise residential 2% marginal rate by 1 percentage point",
            "2026_27_yield_m": 420,
            "2027_28_yield_m": 425,
            "2028_29_yield_m": 490,
        },
        {
            "illustrative_change": "Raise residential 5% marginal rate by 1 percentage point",
            "2026_27_yield_m": 685,
            "2027_28_yield_m": 680,
            "2028_29_yield_m": 815,
        },
        {
            "illustrative_change": "Raise residential 12% marginal rate by 1 percentage point",
            "2026_27_yield_m": -25,
            "2027_28_yield_m": -60,
            "2028_29_yield_m": -60,
        },
        {
            "illustrative_change": "Increase HRAD by 1 percentage point",
            "2026_27_yield_m": -45,
            "2027_28_yield_m": -130,
            "2028_29_yield_m": -50,
        },
    ]
    results = {
        "method": "Ex ante stylised calculation using updated OBR/HMRC-informed residential SDLT semi-elasticities. No observed post-change evidence is used.",
        "elasticities": {
            "year_1_transaction": {
                "under_250k": -7.0,
                "250k_to_1m": -5.0,
                "above_1m": -6.0,
            },
            "year_1_total_transaction_plus_price": {
                "under_250k": -8.5,
                "250k_to_1m": -6.0,
                "above_1m": -7.0,
            },
            "interpretation": "A semi-elasticity is the percentage change in transactions, or transactions plus prices, for a 1 percentage point increase in the effective tax rate at that price.",
        },
        "ready_reckoner_selected_rows": ready_reckoner,
        "stylised_rows": rows,
    }
    (OUT / "phase0_theory_elasticity.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    md: list[str] = []
    md.append("## Part 1 Interim Results: Ex Ante SDLT Elasticity Calculation")
    md.append("")
    md.append("Updated: 2026-05-26.")
    md.append("")
    md.append("This calculation deliberately ignores the observed post-April 2025 evidence. It asks what HMRC/OBR elasticity assumptions would suggest before looking at the data.")
    md.append("")
    md.append("Sources and assumptions:")
    md.append("")
    md.append("- OBR's 2017 supplementary release says the updated residential SDLT transaction semi-elasticities were informed by initial HMRC analysis of the 2014 slab-to-slice reform.")
    md.append("- The release defines a semi-elasticity as the percentage change in transactions or prices from a 1 percentage point increase in the SDLT rate at a given price.")
    md.append("- Year 1 transaction semi-elasticities used here: -7.0 under GBP250k, -5.0 from GBP250k to GBP1m, and -6.0 above GBP1m.")
    md.append("- Year 1 total semi-elasticities, including price response, used here: -8.5 under GBP250k, -6.0 from GBP250k to GBP1m, and -7.0 above GBP1m.")
    md.append("- HMRC's June 2025 ready reckoner estimates positive yields from raising the residential 2% and 5% marginal rates by 1 percentage point, but negative yields from raising the 12% rate and HRAD by 1 percentage point.")
    md.append("")
    md.append("### Standard Purchaser")
    md.append("")
    md.append("| Price | Old tax | New tax | Tax change | Effective tax-rate change | Predicted transaction change | Predicted transaction+price change |")
    md.append("| ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for row in rows:
        if row["buyer_type"] != "standard":
            continue
        md.append(
            f"| {fmt_money(row['price'])} | {fmt_money(row['old_tax'])} | {fmt_money(row['new_tax'])} | {fmt_money(row['tax_change'])} | {fmt_pp(row['effective_tax_rate_change_pp'])} | {fmt_pct(row['predicted_transaction_change_pct'])} | {fmt_pct(row['predicted_transaction_plus_price_change_pct'])} |"
        )
    md.append("")
    md.append("### First-Time Buyer")
    md.append("")
    md.append("| Price | Old tax | New tax | Tax change | Effective tax-rate change | Predicted transaction change | Predicted transaction+price change |")
    md.append("| ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for row in rows:
        if row["buyer_type"] != "first_time_buyer":
            continue
        md.append(
            f"| {fmt_money(row['price'])} | {fmt_money(row['old_tax'])} | {fmt_money(row['new_tax'])} | {fmt_money(row['tax_change'])} | {fmt_pp(row['effective_tax_rate_change_pp'])} | {fmt_pct(row['predicted_transaction_change_pct'])} | {fmt_pct(row['predicted_transaction_plus_price_change_pct'])} |"
        )
    md.append("")
    md.append("### Selected HMRC Ready Reckoner Rows")
    md.append("")
    md.append("| Illustrative tax change | 2026-27 GBPm | 2027-28 GBPm | 2028-29 GBPm |")
    md.append("| --- | ---: | ---: | ---: |")
    for row in ready_reckoner:
        md.append(
            f"| {row['illustrative_change']} | {row['2026_27_yield_m']:,} | {row['2027_28_yield_m']:,} | {row['2028_29_yield_m']:,} |"
        )
    md.append("")
    md.append("Findings:")
    md.append("")
    md.append("- Theory does predict fewer transactions when SDLT effective tax rates rise. For a standard buyer at GBP300k, the tax rises by GBP2,500, the effective tax-rate rise is 0.83 percentage points, and the year 1 transaction semi-elasticity implies roughly a 4.2% transaction fall.")
    md.append("- For standard buyers above GBP250k, the April 2025 threshold reversal usually adds GBP2,500 of tax. The transaction effect therefore declines as a percentage of price: about 4.2% at GBP300k, 2.5% at GBP500k, and 1.7% at GBP750k.")
    md.append("- First-time buyers around the old/new relief boundary face larger effective tax-rate changes. A GBP425k FTB goes from zero SDLT to GBP6,250, implying a 1.47 percentage point effective tax-rate rise and a roughly 7.4% predicted transaction fall.")
    md.append("- The ready reckoner is consistent with the idea that modest increases in lower marginal rates still raise revenue after behavioural response. It is also consistent with much higher SDLT rates being near or past the revenue-maximising point: raising the 12% rate or HRAD by 1 percentage point has negative estimated yield.")
    md.append("- Ex ante, therefore, the expected effect is not `no behavioural response`; it is `some transaction drag, but likely positive receipts from restoring the lower threshold bands unless the behavioural response is very large or concentrated in high-tax cases`.")
    text = "\n".join(md)
    (OUT / "phase0_theory_elasticity.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
