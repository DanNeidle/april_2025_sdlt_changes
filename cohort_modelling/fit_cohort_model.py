# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import differential_evolution, minimize

import cohort_model as model


OUT = Path(__file__).resolve().parent / "outputs"
FIT_QUARTERS = ["2024 Q1", "2024 Q2", "2024 Q3", "2024 Q4", "2025 Q1"]
BETA_BOUNDS = (0.0, 5.0)
FTB_MULTIPLIER_BOUNDS = (0.2, 2.5)
OTHER_PROPERTY_WEIGHT_BOUNDS = (0.0, 1.0)
RECEIPT_OBJECTIVE_WEIGHT = 1.0
FTBR_CLAIMS_OBJECTIVE_WEIGHT = 1.0


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_fit_arrays(rows: list[dict[str, Any]]) -> dict[str, Any]:
    fit_rows = [row for row in rows if row["quarter"] in FIT_QUARTERS]
    quarter_idx = np.array([FIT_QUARTERS.index(row["quarter"]) for row in fit_rows], dtype=np.int64)

    group_lookup: dict[tuple[str, int], int] = {}
    group_ids = []
    for row in fit_rows:
        key = (row["district"], row["year"])
        if key not in group_lookup:
            group_lookup[key] = len(group_lookup)
        group_ids.append(group_lookup[key])

    return {
        "rows": fit_rows,
        "quarter_idx": quarter_idx,
        "group_ids": np.array(group_ids, dtype=np.int64),
        "group_count": len(group_lookup),
        "price": np.array([row["price"] for row in fit_rows], dtype=np.float64),
        "target_ftb_share": np.array([row["target_ftb_share_base"] for row in fit_rows], dtype=np.float64),
        "hpi_ftb_average_price": np.array([row["hpi_ftb_average_price_base"] for row in fit_rows], dtype=np.float64),
        "standard_tax": np.array([row["standard_tax"] for row in fit_rows], dtype=np.float64),
        "ftb_tax": np.array([row["ftb_tax"] for row in fit_rows], dtype=np.float64),
        "hrad_tax": np.array([row["hrad_tax"] for row in fit_rows], dtype=np.float64),
        "ftbr_benefit": np.array([row["standard_tax"] - row["ftb_tax"] for row in fit_rows], dtype=np.float64),
        "is_other_property_type": np.array([1.0 if row["property_type"] == "O" else 0.0 for row in fit_rows], dtype=np.float64),
    }


def add_static_probability_inputs(rows: list[dict[str, Any]]) -> None:
    ftb_shares = model.load_ftb_share_by_district()
    hpi_prices = model.load_hpi_buyer_prices()
    national_default = sum(ftb_shares.values()) / len(ftb_shares)

    region_values: dict[str, list[float]] = {}
    for row in rows:
        share = ftb_shares.get(row["district"])
        if share is not None:
            region_values.setdefault(row["region"], []).append(share)
    region_defaults = {
        region: sum(values) / len(values)
        for region, values in region_values.items()
        if values
    }

    for row in rows:
        row["target_ftb_share_base"] = ftb_shares.get(row["district"], region_defaults.get(row["region"], national_default))
        hpi_region = model.HPI_REGION_ALIASES.get(row["region"], row["region"])
        ftb_avg, former_avg = hpi_prices.get((hpi_region, row["month"])) or hpi_prices.get(("England", row["month"])) or (250_000, 300_000)
        row["hpi_ftb_average_price_base"] = ftb_avg
        row["hpi_former_owner_average_price_base"] = former_avg


def fit_objective_factory(arrays: dict[str, Any], hmrc_targets: dict[str, dict[str, float]]):
    hmrc_receipts = np.array([hmrc_targets[q]["hmrc_residential_receipts"] for q in FIT_QUARTERS], dtype=np.float64)
    hmrc_hrad = np.array([hmrc_targets[q]["hmrc_hrad_receipts"] for q in FIT_QUARTERS], dtype=np.float64)
    hmrc_ftbr_claims = np.array([hmrc_targets[q]["hmrc_ftbr_claims"] for q in FIT_QUARTERS], dtype=np.float64)

    quarter_idx = arrays["quarter_idx"]
    group_ids = arrays["group_ids"]
    group_count = arrays["group_count"]
    price = arrays["price"]
    target_share = arrays["target_ftb_share"]
    hpi_ftb_price = arrays["hpi_ftb_average_price"]
    standard_tax = arrays["standard_tax"]
    ftb_tax = arrays["ftb_tax"]
    hrad_tax = arrays["hrad_tax"]
    ftbr_benefit = arrays["ftbr_benefit"]
    is_other = arrays["is_other_property_type"]

    def evaluate(beta: float, ftb_multiplier: float, other_property_weight: float) -> dict[str, Any]:
        beta = float(np.clip(beta, *BETA_BOUNDS))
        ftb_multiplier = float(np.clip(ftb_multiplier, *FTB_MULTIPLIER_BOUNDS))
        other_property_weight = float(np.clip(other_property_weight, *OTHER_PROPERTY_WEIGHT_BOUNDS))
        population_weight = np.where(is_other == 1.0, other_property_weight, 1.0)
        target = np.clip(target_share * ftb_multiplier, 0.0, 0.95)
        tilt = np.clip((hpi_ftb_price / np.clip(price, 40_000, None)) ** beta, 0.20, 4.00)
        tilt_sum = np.bincount(group_ids, weights=tilt, minlength=group_count)
        tilt_count = np.bincount(group_ids, minlength=group_count)
        mean_tilt = tilt_sum / np.maximum(tilt_count, 1)
        ftb_prob = np.clip(target * tilt / mean_tilt[group_ids], model.MIN_FTB_PROB, model.MAX_FTB_PROB)

        base_tax = ftb_prob * ftb_tax + (1 - ftb_prob) * standard_tax
        hrad_full_pool = (1 - ftb_prob) * hrad_tax
        hrad_incremental_pool = (1 - ftb_prob) * (hrad_tax - standard_tax)
        ftbr_claim_prob = np.where(ftbr_benefit > 0, ftb_prob, 0.0)

        base_by_q = np.bincount(quarter_idx, weights=base_tax * population_weight, minlength=len(FIT_QUARTERS))
        hrad_full_by_q = np.bincount(quarter_idx, weights=hrad_full_pool * population_weight, minlength=len(FIT_QUARTERS))
        hrad_incremental_by_q = np.bincount(quarter_idx, weights=hrad_incremental_pool * population_weight, minlength=len(FIT_QUARTERS))
        ftb_by_q = np.bincount(quarter_idx, weights=ftb_prob * population_weight, minlength=len(FIT_QUARTERS))
        ftbr_claims_by_q = np.bincount(quarter_idx, weights=ftbr_claim_prob * population_weight, minlength=len(FIT_QUARTERS))
        transactions_by_q = np.bincount(quarter_idx, weights=population_weight, minlength=len(FIT_QUARTERS))

        hrad_share = np.clip(hmrc_hrad / np.maximum(hrad_full_by_q, 1), 0.0, 0.95)
        model_receipts = base_by_q + hrad_share * hrad_incremental_by_q
        receipt_gap_pct = (model_receipts - hmrc_receipts) / hmrc_receipts * 100
        ftbr_gap_pct = (ftbr_claims_by_q - hmrc_ftbr_claims) / hmrc_ftbr_claims * 100
        receipt_rmse = float(np.sqrt(np.mean(receipt_gap_pct**2)))
        ftbr_rmse = float(np.sqrt(np.mean(ftbr_gap_pct**2)))
        objective_score = math.sqrt(
            (
                RECEIPT_OBJECTIVE_WEIGHT * receipt_rmse**2
                + FTBR_CLAIMS_OBJECTIVE_WEIGHT * ftbr_rmse**2
            )
            / (RECEIPT_OBJECTIVE_WEIGHT + FTBR_CLAIMS_OBJECTIVE_WEIGHT)
        )
        return {
            "price_tilt_beta": beta,
            "ftb_share_multiplier": ftb_multiplier,
            "other_property_weight": other_property_weight,
            "objective_score": objective_score,
            "receipt_rmse_pct": receipt_rmse,
            "receipt_mae_pct": float(np.mean(np.abs(receipt_gap_pct))),
            "ftbr_claims_rmse_pct": ftbr_rmse,
            "ftbr_claims_mae_pct": float(np.mean(np.abs(ftbr_gap_pct))),
            "model_receipts": model_receipts,
            "receipt_gap_pct": receipt_gap_pct,
            "ftb_weighted_transactions": ftb_by_q,
            "ftbr_claims": ftbr_claims_by_q,
            "hrad_weighted_transactions": hrad_share * (transactions_by_q - ftb_by_q),
            "hrad_share": hrad_share,
        }

    return evaluate


def optimise(evaluate) -> tuple[dict[str, Any], list[dict[str, float]]]:
    trace: list[dict[str, float]] = []
    cache: dict[tuple[float, float], dict[str, Any]] = {}

    def evaluate_cached(x: np.ndarray) -> dict[str, Any]:
        beta = float(np.clip(x[0], *BETA_BOUNDS))
        mult = float(np.clip(x[1], *FTB_MULTIPLIER_BOUNDS))
        other = float(np.clip(x[2], *OTHER_PROPERTY_WEIGHT_BOUNDS))
        key = (round(beta, 7), round(mult, 7), round(other, 7))
        if key not in cache:
            result = evaluate(beta, mult, other)
            cache[key] = result
            trace.append(
                {
                    "evaluation": len(trace),
                    "price_tilt_beta": result["price_tilt_beta"],
                    "ftb_share_multiplier": result["ftb_share_multiplier"],
                    "other_property_weight": result["other_property_weight"],
                    "objective_score": result["objective_score"],
                    "receipt_rmse_pct": result["receipt_rmse_pct"],
                    "receipt_mae_pct": result["receipt_mae_pct"],
                    "ftbr_claims_rmse_pct": result["ftbr_claims_rmse_pct"],
                    "ftbr_claims_mae_pct": result["ftbr_claims_mae_pct"],
                }
            )
        return cache[key]

    def objective(x: np.ndarray) -> float:
        return evaluate_cached(x)["objective_score"]

    bounds = [BETA_BOUNDS, FTB_MULTIPLIER_BOUNDS, OTHER_PROPERTY_WEIGHT_BOUNDS]
    global_result = differential_evolution(
        objective,
        bounds=bounds,
        seed=1,
        maxiter=35,
        popsize=8,
        tol=1e-5,
        polish=False,
        updating="immediate",
    )
    local_result = minimize(
        objective,
        global_result.x,
        method="Powell",
        bounds=bounds,
        options={"xtol": 1e-5, "ftol": 1e-5, "maxiter": 120},
    )
    best_x = local_result.x if local_result.fun <= global_result.fun else global_result.x
    best = evaluate_cached(best_x)
    trace.sort(key=lambda row: row["objective_score"])
    return best, trace


def write_outputs(best: dict[str, Any], trace: list[dict[str, float]], rows: list[dict[str, Any]], hmrc: dict[str, dict[str, float]]) -> None:
    model.add_ftb_probabilities(
        rows,
        price_tilt_beta=best["price_tilt_beta"],
        ftb_share_multiplier=best["ftb_share_multiplier"],
    )
    for row in rows:
        row["population_weight"] = best["other_property_weight"] if row["property_type"] == "O" else 1.0
    calibration = model.quarterly_calibration(rows, hmrc)
    regional, england = model.monthly_cohorts(rows, calibration)

    write_csv(OUT / "fit_trace.csv", trace)
    write_csv(OUT / "fitted_quarterly_revenue_fit.csv", calibration)
    write_csv(OUT / "fitted_monthly_cohorts_england.csv", england)
    write_csv(OUT / "fitted_monthly_cohorts_by_region.csv", regional)

    result_json = {
        "fit_quarters": FIT_QUARTERS,
        "objective": "Minimise equal-weight combined RMSE of percentage deviation from HMRC residential receipts and HMRC FTBR claims over the five fit quarters.",
        "method": "SciPy differential_evolution over bounded parameters, polished with bounded Powell minimisation.",
        "best": {
            key: value
            for key, value in best.items()
            if not isinstance(value, np.ndarray)
        },
    }
    (OUT / "fit_results.json").write_text(json.dumps(result_json, indent=2), encoding="utf-8")

    by_quarter = {row["quarter"]: row for row in calibration}
    lines = [
        "# Fitted Cohort Model",
        "",
        "This fits the cohort model parameters to minimise equal-weight percentage-error RMSE against HMRC residential receipts and HMRC FTBR claims for 2024 Q1 to 2025 Q1.",
        "",
        "The fit changes only cohort-allocation parameters. It still does not apply any transaction-response prediction from the April 2025 SDLT change.",
        "",
        "## Best Parameters",
        "",
        f"- Price-tilt beta: {best['price_tilt_beta']:.3f}",
        f"- FTB local-share multiplier: {best['ftb_share_multiplier']:.3f}",
        f"- Price Paid `O` property-type weight: {best['other_property_weight']:.3f}",
        f"- Combined objective score: {best['objective_score']:.2f}%",
        f"- Residential receipts RMSE: {best['receipt_rmse_pct']:.2f}%",
        f"- Residential receipts mean absolute error: {best['receipt_mae_pct']:.2f}%",
        f"- FTBR claims RMSE diagnostic: {best['ftbr_claims_rmse_pct']:.2f}%",
        "",
        "## Five-Quarter Fit",
        "",
        "| Quarter | Model residential receipts | HMRC residential receipts | Gap | Weighted FTB | Weighted HRAD | Model FTBR claims | HMRC FTBR claims |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for quarter in FIT_QUARTERS:
        row = by_quarter[quarter]
        lines.append(
            f"| {quarter} | "
            f"GBP{model.fmt_money_m(row['model_residential_receipts'])}m | "
            f"GBP{model.fmt_money_m(row['hmrc_residential_receipts'])}m | "
            f"{row['residential_receipts_gap_pct']:.1f}% | "
            f"{row['ftb_weighted_transactions']:,.0f} | "
            f"{row['hrad_weighted_transactions']:,.0f} | "
            f"{row['ftbr_weighted_claims']:,.0f} | "
            f"{row['hmrc_ftbr_claims']:,.0f} |"
        )
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- This is an in-sample fit. It should not be treated as validation.",
            "- FTBR claims are included in the objective because they are the best direct observed constraint on the FTB cohort.",
            "- HRAD shares remain calibrated to HMRC HRAD receipts where available.",
            "- A simulated annealing approach is possible, but this three-parameter objective is low-dimensional enough for SciPy differential evolution followed by local Powell polishing.",
        ]
    )
    (OUT / "fit_summary.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = model.transaction_rows(include_other_property_type=True)
    add_static_probability_inputs(rows)
    arrays = build_fit_arrays(rows)
    hmrc = model.load_hmrc_quarterly_targets()
    evaluate = fit_objective_factory(arrays, hmrc)
    best, trace = optimise(evaluate)
    write_outputs(best, trace, rows, hmrc)


if __name__ == "__main__":
    main()
