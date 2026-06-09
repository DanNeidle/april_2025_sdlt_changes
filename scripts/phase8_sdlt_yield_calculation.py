# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from datetime import datetime

import pandas as pd

from phase1_reproduce_numbers import DATA, OUT, percent_change
from phase4_price_band_exposure import load_region_lookup, norm_name
from phase5b_panel_exposure_test import load_transactions as load_panel_transactions


PRICE_FILES = [
    DATA / "price_paid" / "pp-2024.csv",
    DATA / "price_paid" / "pp-2025.csv",
]

POST_START = datetime(2025, 4, 1)
POST_END = datetime(2025, 12, 31)
BASE_START = datetime(2024, 4, 1)
BASE_END = datetime(2024, 12, 31)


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

OLD_HRAD = [
    (250_000, 0.05),
    (925_000, 0.10),
    (1_500_000, 0.15),
    (None, 0.17),
]

NEW_HRAD = [
    (125_000, 0.05),
    (250_000, 0.07),
    (925_000, 0.10),
    (1_500_000, 0.15),
    (None, 0.17),
]


def sdlt_old_standard(price: int) -> float:
    return band_tax(price, OLD_STANDARD)


def sdlt_new_standard(price: int) -> float:
    return band_tax(price, NEW_STANDARD)


def sdlt_old_ftb(price: int) -> float:
    if price <= 625_000:
        return band_tax(price, [(425_000, 0.00), (625_000, 0.05)])
    return sdlt_old_standard(price)


def sdlt_new_ftb(price: int) -> float:
    if price <= 500_000:
        return band_tax(price, [(300_000, 0.00), (500_000, 0.05)])
    return sdlt_new_standard(price)


def sdlt_old_hrad(price: int) -> float:
    return band_tax(price, OLD_HRAD)


def sdlt_new_hrad(price: int) -> float:
    return band_tax(price, NEW_HRAD)


SCENARIOS = {
    "standard_owner_occupier": (sdlt_old_standard, sdlt_new_standard),
    "first_time_buyer_if_eligible": (sdlt_old_ftb, sdlt_new_ftb),
    "additional_property_hrad": (sdlt_old_hrad, sdlt_new_hrad),
}


def fmt_money(value: float) -> str:
    return f"{value / 1_000_000:,.1f}"


def fmt_count(value: float) -> str:
    return f"{value:,.0f}"


def fmt_pct(value: float) -> str:
    return f"{value:.1f}%"


def period_for(dt: datetime) -> str | None:
    if BASE_START <= dt <= BASE_END:
        return "Apr-Dec 2024"
    if POST_START <= dt <= POST_END:
        return "Apr-Dec 2025"
    return None


def load_transaction_level() -> pd.DataFrame:
    lookup = load_region_lookup()
    panel, exposure = load_panel_transactions()
    exposure = exposure.set_index("district")

    rows = []
    for path in PRICE_FILES:
        with path.open(newline="", encoding="utf-8") as f:
            for row in csv.reader(f):
                try:
                    price = int(row[1])
                    dt = datetime.strptime(row[2][:10], "%Y-%m-%d")
                except (ValueError, IndexError):
                    continue
                period = period_for(dt)
                if not period:
                    continue
                district = norm_name(row[12] if len(row) > 12 else "")
                region = lookup.get(district)
                if not region or district not in exposure.index:
                    continue
                exp = exposure.loc[district]
                rows.append(
                    {
                        "price": price,
                        "date": dt,
                        "period": period,
                        "district": district,
                        "region": region,
                        "high_exposure": bool(exp["high_exposure"]),
                        "low_exposure": bool(exp["low_exposure"]),
                        "share_over_300k": float(exp["share_over_300k"]),
                    }
                )
    tx = pd.DataFrame(rows)
    for scenario, (old_calc, new_calc) in SCENARIOS.items():
        tx[f"{scenario}_old_tax"] = tx["price"].map(old_calc)
        tx[f"{scenario}_new_tax"] = tx["price"].map(new_calc)
        tx[f"{scenario}_mechanical_gain"] = tx[f"{scenario}_new_tax"] - tx[f"{scenario}_old_tax"]
    return tx


def group_name(row: pd.Series) -> str:
    if row["high_exposure"]:
        return "High exposure LADs"
    if row["low_exposure"]:
        return "Low exposure LADs"
    return "Middle exposure LADs"


def scenario_summary(tx: pd.DataFrame, scenario: str) -> list[dict[str, object]]:
    rows = []
    for period, df in tx.groupby("period"):
        old_tax = float(df[f"{scenario}_old_tax"].sum())
        new_tax = float(df[f"{scenario}_new_tax"].sum())
        gain = float(df[f"{scenario}_mechanical_gain"].sum())
        rows.append(
            {
                "scenario": scenario,
                "period": period,
                "transactions": int(len(df)),
                "old_threshold_tax": old_tax,
                "new_threshold_tax": new_tax,
                "mechanical_gain": gain,
                "mechanical_gain_per_transaction": gain / len(df),
                "old_tax_per_transaction": old_tax / len(df),
                "new_tax_per_transaction": new_tax / len(df),
            }
        )
    return rows


def exposure_group_summary(tx: pd.DataFrame, scenario: str) -> list[dict[str, object]]:
    df = tx.copy()
    df["exposure_group"] = df.apply(group_name, axis=1)
    rows = []
    for (period, group), sub in df.groupby(["period", "exposure_group"]):
        old_tax = float(sub[f"{scenario}_old_tax"].sum())
        new_tax = float(sub[f"{scenario}_new_tax"].sum())
        gain = float(sub[f"{scenario}_mechanical_gain"].sum())
        rows.append(
            {
                "scenario": scenario,
                "period": period,
                "group": group,
                "transactions": int(len(sub)),
                "old_threshold_tax": old_tax,
                "new_threshold_tax": new_tax,
                "mechanical_gain": gain,
                "mechanical_gain_per_transaction": gain / len(sub),
                "old_tax_per_transaction": old_tax / len(sub),
            }
        )
    return rows


def behavioural_offset(tx: pd.DataFrame, scenario: str) -> dict[str, object]:
    post = tx[tx["period"] == "Apr-Dec 2025"]
    base = tx[tx["period"] == "Apr-Dec 2024"]

    post_old_tax_total = float(post[f"{scenario}_old_tax"].sum())
    post_mech_gain = float(post[f"{scenario}_mechanical_gain"].sum())
    post_old_tax_per_tx = post_old_tax_total / len(post)

    total_drop = len(base) - len(post)
    lost_revenue_if_all_drop_policy = total_drop * post_old_tax_per_tx
    break_even_share = post_mech_gain / lost_revenue_if_all_drop_policy if lost_revenue_if_all_drop_policy else math.nan

    high_post = post[post["high_exposure"]]
    high_old_tax_per_tx = float(high_post[f"{scenario}_old_tax"].mean())
    indicator_effect = math.exp(-0.073) - 1
    high_lost_tx = len(high_post) * (1 / (1 + indicator_effect) - 1)
    high_lost_old_tax = high_lost_tx * high_old_tax_per_tx

    net_after_high_exposure_loss = post_mech_gain - high_lost_old_tax

    return {
        "scenario": scenario,
        "post_transactions": int(len(post)),
        "base_transactions": int(len(base)),
        "observed_transaction_drop": int(total_drop),
        "mechanical_gain_observed_post_transactions": post_mech_gain,
        "average_old_tax_post_transaction": post_old_tax_per_tx,
        "lost_revenue_if_all_drop_policy": lost_revenue_if_all_drop_policy,
        "break_even_share_of_observed_drop": break_even_share,
        "high_exposure_indicator_effect": indicator_effect,
        "high_exposure_observed_post_transactions": int(len(high_post)),
        "high_exposure_implied_lost_transactions": high_lost_tx,
        "high_exposure_lost_old_tax": high_lost_old_tax,
        "net_after_high_exposure_loss": net_after_high_exposure_loss,
    }


def price_examples() -> list[dict[str, object]]:
    examples = []
    for price in [250_000, 295_000, 300_000, 425_000, 500_000, 625_000, 750_000]:
        row: dict[str, object] = {"price": price}
        for scenario, (old_calc, new_calc) in SCENARIOS.items():
            old = old_calc(price)
            new = new_calc(price)
            row[f"{scenario}_old"] = old
            row[f"{scenario}_new"] = new
            row[f"{scenario}_change"] = new - old
        examples.append(row)
    return examples


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tx = load_transaction_level()

    summaries = []
    group_summaries = []
    offsets = []
    for scenario in SCENARIOS:
        summaries.extend(scenario_summary(tx, scenario))
        group_summaries.extend(exposure_group_summary(tx, scenario))
        offsets.append(behavioural_offset(tx, scenario))

    results = {
        "source_files": [str(path) for path in PRICE_FILES],
        "coverage": {
            "geography": "England only, matched Price Paid local authorities",
            "periods": ["Apr-Dec 2024", "Apr-Dec 2025"],
            "note": "Price Paid Data does not identify first-time buyers, HRAD/additional-property buyers, non-resident surcharge, companies, linked transactions, leases, relief claims, or NI transactions.",
        },
        "rates": {
            "old_standard": OLD_STANDARD,
            "new_standard": NEW_STANDARD,
            "old_hrad": OLD_HRAD,
            "new_hrad": NEW_HRAD,
            "old_ftb": "0% to GBP425k and 5% GBP425k-GBP625k if price <= GBP625k; otherwise old standard rates",
            "new_ftb": "0% to GBP300k and 5% GBP300k-GBP500k if price <= GBP500k; otherwise new standard rates",
        },
        "price_examples": price_examples(),
        "scenario_summaries": summaries,
        "exposure_group_summaries": group_summaries,
        "behavioural_offsets": offsets,
    }
    (OUT / "phase8_sdlt_yield_calculation.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    post_rows = [r for r in summaries if r["period"] == "Apr-Dec 2025"]
    offset_by_scenario = {r["scenario"]: r for r in offsets}

    md: list[str] = []
    md.append("## Phase 8 Interim Results: SDLT Yield Calculation")
    md.append("")
    md.append("Updated: 2026-05-26.")
    md.append("")
    md.append("Coverage: HM Land Registry Price Paid Data for England, Apr-Dec 2024 and Apr-Dec 2025, matched to ONS English regions/local authorities. This is a transaction-price simulation, not HMRC administrative SDLT liability data.")
    md.append("")
    md.append("Rate inputs:")
    md.append("")
    md.append("- GOV.UK current residential SDLT rates: standard nil-rate band is GBP125k; first-time buyers pay 0% up to GBP300k and 5% from GBP300k to GBP500k if the price is not over GBP500k; additional-property purchases usually pay 5 percentage points on top.")
    md.append("- GOV.UK temporary-threshold measure: from 23 September 2022 to 31 March 2025, the standard nil-rate band was GBP250k; first-time-buyer nil-rate threshold was GBP425k and the FTB relief cap was GBP625k.")
    md.append("")
    md.append("### Examples")
    md.append("")
    md.append("| Price | Standard old | Standard new | Change | FTB old | FTB new | Change | HRAD old | HRAD new | Change |")
    md.append("| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for row in price_examples():
        md.append(
            f"| GBP{fmt_count(row['price'])} | GBP{fmt_count(row['standard_owner_occupier_old'])} | GBP{fmt_count(row['standard_owner_occupier_new'])} | GBP{fmt_count(row['standard_owner_occupier_change'])} | GBP{fmt_count(row['first_time_buyer_if_eligible_old'])} | GBP{fmt_count(row['first_time_buyer_if_eligible_new'])} | GBP{fmt_count(row['first_time_buyer_if_eligible_change'])} | GBP{fmt_count(row['additional_property_hrad_old'])} | GBP{fmt_count(row['additional_property_hrad_new'])} | GBP{fmt_count(row['additional_property_hrad_change'])} |"
        )
    md.append("")
    md.append("### Observed Apr-Dec 2025 Transactions")
    md.append("")
    md.append("| Scenario | Transactions | Old-threshold simulated tax GBPm | New-threshold simulated tax GBPm | Mechanical gain GBPm | Gain per transaction |")
    md.append("| --- | ---: | ---: | ---: | ---: | ---: |")
    for row in post_rows:
        md.append(
            f"| {row['scenario']} | {fmt_count(row['transactions'])} | {fmt_money(row['old_threshold_tax'])} | {fmt_money(row['new_threshold_tax'])} | {fmt_money(row['mechanical_gain'])} | GBP{fmt_count(row['mechanical_gain_per_transaction'])} |"
        )
    md.append("")
    md.append("### Behavioural Offset")
    md.append("")
    md.append("This asks how much transaction loss would be needed to offset the mechanical yield gain on observed Apr-Dec 2025 transactions. The lost-transaction revenue is valued at the simulated old-threshold tax per transaction, because the counterfactual is no April 2025 threshold reversal.")
    md.append("")
    md.append("| Scenario | Observed Apr-Dec transaction drop vs 2024 | Mechanical gain GBPm | Lost revenue if all observed drop was policy-caused GBPm | Break-even share of observed drop | Panel-implied high-exposure lost tx | Revenue loss from those tx GBPm | Net after panel-implied loss GBPm |")
    md.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for row in offsets:
        md.append(
            f"| {row['scenario']} | {fmt_count(row['observed_transaction_drop'])} | {fmt_money(row['mechanical_gain_observed_post_transactions'])} | {fmt_money(row['lost_revenue_if_all_drop_policy'])} | {fmt_pct(row['break_even_share_of_observed_drop'] * 100)} | {fmt_count(row['high_exposure_implied_lost_transactions'])} | {fmt_money(row['high_exposure_lost_old_tax'])} | {fmt_money(row['net_after_high_exposure_loss'])} |"
        )
    md.append("")
    md.append("Findings:")
    md.append("")
    standard_offset = offset_by_scenario["standard_owner_occupier"]
    ftb_offset = offset_by_scenario["first_time_buyer_if_eligible"]
    hrad_offset = offset_by_scenario["additional_property_hrad"]
    md.append(f"- Under the standard-owner scenario, applying the post-April 2025 thresholds to observed Apr-Dec 2025 English Price Paid transactions mechanically raises simulated SDLT by GBP{fmt_money(standard_offset['mechanical_gain_observed_post_transactions'])}m relative to the old temporary thresholds.")
    md.append(f"- If every Apr-Dec 2025 transaction were treated as first-time-buyer eligible where possible, the mechanical gain is larger, GBP{fmt_money(ftb_offset['mechanical_gain_observed_post_transactions'])}m, because the FTB nil-rate band and eligibility cap fell sharply.")
    md.append(f"- Under HRAD, the mechanical gain is GBP{fmt_money(hrad_offset['mechanical_gain_observed_post_transactions'])}m, essentially the same as the standard scenario because the 5 percentage-point surcharge is unchanged between old and new threshold structures.")
    md.append(f"- The observed Apr-Dec transaction drop from 2024 to 2025 is {fmt_count(standard_offset['observed_transaction_drop'])}. Under the standard-owner scenario, the threshold change would only be revenue-negative in this simple framework if more than {fmt_pct(standard_offset['break_even_share_of_observed_drop'] * 100)} of that entire observed drop were caused by the policy.")
    md.append(f"- Using the earlier panel estimate for high-exposure districts implies around {fmt_count(standard_offset['high_exposure_implied_lost_transactions'])} deterred high-exposure transactions. Valued at old-threshold standard SDLT, that is about GBP{fmt_money(standard_offset['high_exposure_lost_old_tax'])}m of lost receipts, leaving a positive net of about GBP{fmt_money(standard_offset['net_after_high_exposure_loss'])}m against the mechanical gain.")
    md.append("")
    md.append("Caveats:")
    md.append("")
    md.append("- This is not HMRC administrative tax data. It excludes Northern Ireland, does not capture lease rent, linked transactions, reliefs other than stylised FTB relief, companies, non-resident surcharge, mixed-use transactions, or actual HRAD status.")
    md.append("- The first-time-buyer scenario is an upper-bound style sensitivity: Price Paid Data does not identify first-time buyers, so it treats every transaction as FTB where price-eligible.")
    md.append("- The behavioural offset uses the earlier high-exposure panel estimate as a rough transaction-loss input. It is not a full structural behavioural model.")
    md.append("- Recent Price Paid registrations can be incomplete, particularly late 2025.")
    text = "\n".join(md)
    (OUT / "phase8_sdlt_yield_calculation.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
