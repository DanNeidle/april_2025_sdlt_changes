# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime

from phase0_theory_elasticity import (
    new_ftb,
    new_standard,
    old_ftb,
    old_standard,
    predicted_change,
    transaction_elasticity,
)
from phase1_reproduce_numbers import DATA, OUT, percent_change
from phase4_price_band_exposure import load_region_lookup, norm_name
from phase5b_panel_exposure_test import load_transactions as load_panel_transactions


PRICE_FILES = [
    DATA / "price_paid" / "pp-2024.csv",
    DATA / "price_paid" / "pp-2025.csv",
]


def actual_period_for(dt: datetime) -> str | None:
    if datetime(2024, 4, 1) <= dt <= datetime(2024, 12, 31):
        return "Apr-Dec 2024"
    if datetime(2025, 4, 1) <= dt <= datetime(2025, 12, 31):
        return "Apr-Dec 2025"
    return None


def is_pre_change(dt: datetime) -> bool:
    return dt < datetime(2025, 4, 1)


def exposure_group(high: bool, low: bool) -> str:
    if high:
        return "High exposure LADs"
    if low:
        return "Low exposure LADs"
    return "Middle exposure LADs"


def fmt_pct(value: float) -> str:
    return f"{value:.1f}%"


def fmt_count(value: float) -> str:
    return f"{value:,.0f}"


def avg(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    lookup = load_region_lookup()
    _, exposure = load_panel_transactions()
    exposure = exposure.set_index("district")

    theory: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    actual_counts: dict[str, Counter[str]] = defaultdict(Counter)

    for path in PRICE_FILES:
        with path.open(newline="", encoding="utf-8") as f:
            for row in csv.reader(f):
                try:
                    price = int(row[1])
                    dt = datetime.strptime(row[2][:10], "%Y-%m-%d")
                except (ValueError, IndexError):
                    continue
                district = norm_name(row[12] if len(row) > 12 else "")
                if district not in exposure.index or district not in lookup:
                    continue
                exp = exposure.loc[district]
                group = exposure_group(bool(exp["high_exposure"]), bool(exp["low_exposure"]))
                actual_period = actual_period_for(dt)
                if actual_period:
                    actual_counts[actual_period][group] += 1
                    actual_counts[actual_period]["England"] += 1

                if is_pre_change(dt):
                    e = transaction_elasticity(price)
                    standard_pred = predicted_change(price, old_standard(price), new_standard(price), e)
                    ftb_pred = predicted_change(price, old_ftb(price), new_ftb(price), e)
                    theory[group]["standard_owner_occupier"].append(standard_pred)
                    theory[group]["first_time_buyer_if_eligible"].append(ftb_pred)
                    theory["England"]["standard_owner_occupier"].append(standard_pred)
                    theory["England"]["first_time_buyer_if_eligible"].append(ftb_pred)

    theory_rows = []
    for group in ["England", "High exposure LADs", "Middle exposure LADs", "Low exposure LADs"]:
        for scenario in ["standard_owner_occupier", "first_time_buyer_if_eligible"]:
            vals = theory[group][scenario]
            theory_rows.append(
                {
                    "group": group,
                    "scenario": scenario,
                    "pre_change_transactions": len(vals),
                    "elasticity_predicted_average_transaction_change_pct": avg(vals),
                }
            )

    actual_rows = []
    for group in ["England", "High exposure LADs", "Middle exposure LADs", "Low exposure LADs"]:
        base = actual_counts["Apr-Dec 2024"][group]
        post = actual_counts["Apr-Dec 2025"][group]
        actual_rows.append(
            {
                "group": group,
                "apr_dec_2024_transactions": base,
                "apr_dec_2025_transactions": post,
                "actual_change_pct": percent_change(post, base),
            }
        )

    high_actual = next(r for r in actual_rows if r["group"] == "High exposure LADs")
    low_actual = next(r for r in actual_rows if r["group"] == "Low exposure LADs")
    high_standard = next(r for r in theory_rows if r["group"] == "High exposure LADs" and r["scenario"] == "standard_owner_occupier")
    low_standard = next(r for r in theory_rows if r["group"] == "Low exposure LADs" and r["scenario"] == "standard_owner_occupier")
    high_ftb = next(r for r in theory_rows if r["group"] == "High exposure LADs" and r["scenario"] == "first_time_buyer_if_eligible")
    low_ftb = next(r for r in theory_rows if r["group"] == "Low exposure LADs" and r["scenario"] == "first_time_buyer_if_eligible")

    comparisons = {
        "actual_high_minus_low_change_pp": high_actual["actual_change_pct"] - low_actual["actual_change_pct"],
        "theory_standard_high_minus_low_pp": high_standard["elasticity_predicted_average_transaction_change_pct"] - low_standard["elasticity_predicted_average_transaction_change_pct"],
        "theory_ftb_high_minus_low_pp": high_ftb["elasticity_predicted_average_transaction_change_pct"] - low_ftb["elasticity_predicted_average_transaction_change_pct"],
        "panel_high_exposure_additional_effect_pct": -7.1,
    }

    results = {
        "method": "Compare Part 1 elasticity-implied transaction changes from pre-change Price Paid price mix with Part 2 aggregate and panel outcomes.",
        "theory_rows": theory_rows,
        "actual_rows": actual_rows,
        "comparisons": comparisons,
    }
    (OUT / "phase5c_theory_vs_actual.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    md: list[str] = []
    md.append("## Part 2 Addendum: Actual Results Compared With Part 1 Theory")
    md.append("")
    md.append("Updated: 2026-05-26.")
    md.append("")
    md.append("This compares the ex ante elasticity-implied transaction drag from Part 1 with the actual descriptive and panel results in Part 2. The theoretical calculation uses the pre-change Jan 2024-Mar 2025 Price Paid price mix by exposure group.")
    md.append("")
    md.append("### Theory-Implied Average Transaction Drag")
    md.append("")
    md.append("| Group | Scenario | Pre-change transactions | Elasticity-implied average transaction change |")
    md.append("| --- | --- | ---: | ---: |")
    for row in theory_rows:
        md.append(
            f"| {row['group']} | {row['scenario']} | {fmt_count(row['pre_change_transactions'])} | {fmt_pct(row['elasticity_predicted_average_transaction_change_pct'])} |"
        )
    md.append("")
    md.append("### Actual Apr-Dec Transaction Changes")
    md.append("")
    md.append("| Group | Apr-Dec 2024 transactions | Apr-Dec 2025 transactions | Actual change |")
    md.append("| --- | ---: | ---: | ---: |")
    for row in actual_rows:
        md.append(
            f"| {row['group']} | {fmt_count(row['apr_dec_2024_transactions'])} | {fmt_count(row['apr_dec_2025_transactions'])} | {fmt_pct(row['actual_change_pct'])} |"
        )
    md.append("")
    md.append("Comparison:")
    md.append("")
    md.append(f"- Standard-buyer theory alone does not predict a larger high-exposure fall. Because the April 2025 standard-buyer tax increase is usually GBP2,500, it is a larger percentage of lower prices: the high-minus-low predicted gap is {comparisons['theory_standard_high_minus_low_pp']:.1f} percentage points.")
    md.append(f"- The FTB-boundary sensitivity does predict a larger high-exposure fall: the high-minus-low predicted gap is {comparisons['theory_ftb_high_minus_low_pp']:.1f} percentage points, because higher-price areas have more transactions around GBP300k-GBP500k and the FTB relief cap fell from GBP625k to GBP500k.")
    md.append(f"- The actual Apr-Dec aggregate high-minus-low gap is {comparisons['actual_high_minus_low_change_pp']:.1f} percentage points: high-exposure LADs fell {fmt_pct(high_actual['actual_change_pct'])}, while low-exposure LADs fell {fmt_pct(low_actual['actual_change_pct'])}.")
    md.append("- The fixed-effects panel estimate is also in the same direction: high-exposure districts had an additional post-change fall of about 7.1% relative to other districts after area and calendar-month fixed effects.")
    md.append("- So the actual evidence is partly consistent with Part 1. It is not well explained by the standard-buyer threshold effect alone, but it is directionally consistent with the FTB-boundary theory and with a broader high-price-area drag.")
    md.append("- The result is not consistent with a claim that SDLT has no behavioural effect. It is also not, by itself, evidence that the tax change reduced receipts overall.")
    text = "\n".join(md)
    (OUT / "phase5c_theory_vs_actual.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
