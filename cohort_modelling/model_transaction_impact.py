# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import cohort_model as model


ROOT = Path(__file__).resolve().parents[2]
CODE = ROOT / "code"
SCRIPTS = CODE / "scripts"
OUT = Path(__file__).resolve().parent / "outputs"

sys.path.insert(0, str(SCRIPTS))
from phase0_theory_elasticity import transaction_elasticity  # noqa: E402


BASELINE_PRICE_FILES = [model.DATA / "price_paid" / "pp-2024.csv"]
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


def standard_old_threshold(price: int) -> float:
    return model.sliced_tax(price, OLD_STANDARD)


def standard_new_threshold(price: int) -> float:
    return model.sliced_tax(price, NEW_STANDARD)


def ftb_old_threshold(price: int) -> float:
    if price <= 625_000:
        return model.sliced_tax(price, [(425_000, 0.00), (625_000, 0.05)])
    return standard_old_threshold(price)


def ftb_new_threshold(price: int) -> float:
    if price <= 500_000:
        return model.sliced_tax(price, [(300_000, 0.00), (500_000, 0.05)])
    return standard_new_threshold(price)


def hrad_old_threshold(price: int) -> float:
    return standard_old_threshold(price) + price * 0.05


def hrad_new_threshold(price: int) -> float:
    return standard_new_threshold(price) + price * 0.05


def predicted_transaction_change_pct(price: int, old_tax: float, new_tax: float) -> float:
    delta_effective_tax_rate_pp = (new_tax - old_tax) / price * 100
    return transaction_elasticity(price) * delta_effective_tax_rate_pp


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_baseline_rows() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    fit_results = json.loads((OUT / "fit_results.json").read_text(encoding="utf-8"))
    best = fit_results["best"]
    rows = model.transaction_rows(
        include_other_property_type=True,
        price_files=BASELINE_PRICE_FILES,
    )
    model.add_ftb_probabilities(
        rows,
        price_tilt_beta=best["price_tilt_beta"],
        ftb_share_multiplier=best["ftb_share_multiplier"],
        ftb_share_year=2024,
    )
    for row in rows:
        row["population_weight"] = best["other_property_weight"] if row["property_type"] == "O" else 1.0
    hmrc = model.load_hmrc_quarterly_targets()
    calibration = model.quarterly_calibration(rows, hmrc)
    hrad_share_by_quarter = {
        row["quarter"]: row["hrad_share_of_non_ftb_used"]
        for row in calibration
    }
    for row in rows:
        hrad_share = hrad_share_by_quarter[row["quarter"]]
        row["hrad_probability"] = (1 - row["ftb_probability"]) * hrad_share
        row["standard_probability"] = 1 - row["ftb_probability"] - row["hrad_probability"]
    return rows, best


def monthly_predicted_drags(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    monthly: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for row in rows:
        month = row["month"]
        if not month.startswith("2024-"):
            continue
        weight = float(row.get("population_weight", 1.0))
        if weight == 0:
            continue
        price = int(row["price"])
        standard_change = predicted_transaction_change_pct(
            price,
            standard_old_threshold(price),
            standard_new_threshold(price),
        )
        ftb_change = predicted_transaction_change_pct(
            price,
            ftb_old_threshold(price),
            ftb_new_threshold(price),
        )
        hrad_change = predicted_transaction_change_pct(
            price,
            hrad_old_threshold(price),
            hrad_new_threshold(price),
        )
        weighted_change = (
            row["standard_probability"] * standard_change
            + row["ftb_probability"] * ftb_change
            + row["hrad_probability"] * hrad_change
        )
        target = monthly[month]
        target["transactions"] += weight
        target["predicted_change_sum"] += weighted_change * weight
        target["standard_weighted_transactions"] += row["standard_probability"] * weight
        target["ftb_weighted_transactions"] += row["ftb_probability"] * weight
        target["hrad_weighted_transactions"] += row["hrad_probability"] * weight

    out = []
    for month in sorted(monthly):
        item = monthly[month]
        predicted_change_pct = item["predicted_change_sum"] / item["transactions"]
        out.append(
            {
                "baseline_month": month,
                "projection_month": month.replace("2024", "2025", 1),
                "price_paid_transactions": item["transactions"],
                "standard_weighted_transactions": item["standard_weighted_transactions"],
                "ftb_weighted_transactions": item["ftb_weighted_transactions"],
                "hrad_weighted_transactions": item["hrad_weighted_transactions"],
                "predicted_transaction_change_pct": predicted_change_pct,
            }
        )
    return out


def write_summary(monthly_rows: list[dict[str, Any]], best: dict[str, Any]) -> None:
    projected_months = [row for row in monthly_rows if row["projection_month"] >= "2025-04"]
    avg_drag = sum(row["predicted_transaction_change_pct"] * row["price_paid_transactions"] for row in projected_months) / sum(
        row["price_paid_transactions"] for row in projected_months
    )
    lines = [
        "# April 2025 Transaction Impact Projection",
        "",
        "This applies OBR/HMRC transaction semi-elasticities to the fitted cohort model.",
        "",
        "It is a theory-only projection. It does not use observed post-April 2025 transaction falls.",
        "",
        "## Fitted Cohort Parameters Used",
        "",
        f"- Price-tilt beta: {best['price_tilt_beta']:.3f}",
        f"- FTB local-share multiplier: {best['ftb_share_multiplier']:.3f}",
        f"- Price Paid `O` property-type weight: {best['other_property_weight']:.3f}",
        "",
        "## Method",
        "",
        "- Use 2024 Price Paid transactions as the same-month baseline composition.",
        "- Apply fitted standard/FTB/HRAD cohort probabilities to each transaction.",
        "- Calculate old temporary-threshold SDLT and post-April 2025 SDLT for each cohort.",
        "- Convert the tax increase into a percentage-point effective tax-rate rise.",
        "- Apply the OBR year-1 transaction semi-elasticity at that price.",
        "- Aggregate the predicted transaction drag by baseline month.",
        "- Apply each monthly drag to HMRC England and Northern Ireland residential transactions for the same month of 2024.",
        "",
        f"Average Apr-Dec modelled transaction drag: {avg_drag:.2f}%.",
        "",
        "## Monthly Drags",
        "",
        "| Projection month | Predicted transaction drag |",
        "| --- | ---: |",
    ]
    for row in projected_months:
        lines.append(f"| {row['projection_month']} | {row['predicted_transaction_change_pct']:.2f}% |")
    (OUT / "transaction_impact_summary.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    rows, best = build_baseline_rows()
    monthly_rows = monthly_predicted_drags(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUT / "transaction_impact_monthly_drags.csv", monthly_rows)
    write_summary(monthly_rows, best)
    print((OUT / "transaction_impact_summary.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
