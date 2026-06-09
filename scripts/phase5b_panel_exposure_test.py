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
import statsmodels.formula.api as smf

from phase1_reproduce_numbers import DATA, OUT, percent_change
from phase4_price_band_exposure import load_region_lookup, norm_name


PRICE_FILES = [
    DATA / "price_paid" / "pp-2024.csv",
    DATA / "price_paid" / "pp-2025.csv",
]

MONTHS = pd.period_range("2024-01", "2025-12", freq="M")


def fmt(n: float) -> str:
    return f"{n:,.0f}"


def fmt_pct(n: float) -> str:
    return f"{n:.1f}%"


def pct_from_log_coef(coef: float) -> float:
    return (math.exp(coef) - 1) * 100


def period_for(date: pd.Timestamp) -> str:
    if date.year == 2024 and date.month <= 3:
        return "Q1 2024"
    if date.year == 2025 and date.month <= 3:
        return "Q1 2025 forestalling period"
    if date.year == 2024 and date.month >= 4:
        return "Apr-Dec 2024"
    if date.year == 2025 and date.month >= 4:
        return "Apr-Dec 2025 post-change"
    return "other"


def load_transactions() -> tuple[pd.DataFrame, pd.DataFrame]:
    lookup = load_region_lookup()
    monthly: Counter[tuple[str, str, str]] = Counter()
    exposure_counts: dict[str, Counter[str]] = defaultdict(Counter)

    for path in PRICE_FILES:
        with path.open(newline="", encoding="utf-8") as f:
            for row in csv.reader(f):
                try:
                    price = int(row[1])
                    dt = datetime.strptime(row[2][:10], "%Y-%m-%d")
                except (ValueError, IndexError):
                    continue
                district_raw = row[12] if len(row) > 12 else ""
                district_key = norm_name(district_raw)
                region = lookup.get(district_key)
                if not region:
                    continue
                period = pd.Period(dt.strftime("%Y-%m"), freq="M")
                if period not in MONTHS:
                    continue
                monthly[(district_key, region, str(period))] += 1
                if dt < datetime(2025, 4, 1):
                    exposure_counts[district_key]["total"] += 1
                    if price > 300_000:
                        exposure_counts[district_key]["over_300k"] += 1
                    if price > 425_000:
                        exposure_counts[district_key]["over_425k"] += 1

    exposure_rows = []
    for district, counts in exposure_counts.items():
        total = counts["total"]
        if total < 50:
            continue
        exposure_rows.append(
            {
                "district": district,
                "pre_transactions": total,
                "share_over_300k": counts["over_300k"] / total,
                "share_over_425k": counts["over_425k"] / total,
            }
        )
    exposure = pd.DataFrame(exposure_rows)
    exposure["high_exposure"] = exposure["share_over_300k"] >= exposure["share_over_300k"].quantile(2 / 3)
    exposure["low_exposure"] = exposure["share_over_300k"] <= exposure["share_over_300k"].quantile(1 / 3)

    exposure_by_district = exposure.set_index("district")
    rows = []
    for district, exp_row in exposure_by_district.iterrows():
        region = None
        for key_district, key_region, _ in monthly:
            if key_district == district:
                region = key_region
                break
        if not region:
            continue
        for month in MONTHS:
            tx = monthly[(district, region, str(month))]
            date = month.to_timestamp()
            rows.append(
                {
                    "district": district,
                    "region": region,
                    "month": int(date.month),
                    "period": period_for(date),
                    "month_id": str(month),
                    "transactions": tx,
                    "log_transactions": math.log1p(tx),
                    "post_change": int(date.year == 2025 and date.month >= 4),
                    "forestalling": int(date.year == 2025 and date.month <= 3),
                    "share_over_300k": float(exp_row["share_over_300k"]),
                    "high_exposure": int(exp_row["high_exposure"]),
                    "low_exposure": int(exp_row["low_exposure"]),
                }
            )
    return pd.DataFrame(rows), exposure


def aggregate_table(panel: pd.DataFrame) -> list[dict[str, object]]:
    groups = {
        "High exposure LADs, top third by pre-change share over GBP300k": panel[panel["high_exposure"] == 1],
        "Middle exposure LADs": panel[(panel["high_exposure"] == 0) & (panel["low_exposure"] == 0)],
        "Low exposure LADs, bottom third by pre-change share over GBP300k": panel[panel["low_exposure"] == 1],
    }
    rows = []
    for label, df in groups.items():
        by_period = df.groupby("period")["transactions"].sum().to_dict()
        for comparison, later, earlier in [
            ("Q1 2025 vs Q1 2024", "Q1 2025 forestalling period", "Q1 2024"),
            ("Apr-Dec 2025 vs Apr-Dec 2024", "Apr-Dec 2025 post-change", "Apr-Dec 2024"),
        ]:
            new = float(by_period.get(later, 0))
            old = float(by_period.get(earlier, 0))
            rows.append(
                {
                    "group": label,
                    "comparison": comparison,
                    "earlier_period": earlier,
                    "earlier_transactions": old,
                    "later_period": later,
                    "later_transactions": new,
                    "change": new - old,
                    "pct_change": percent_change(new, old) if old else None,
                }
            )
    return rows


def run_models(panel: pd.DataFrame) -> dict[str, dict[str, float]]:
    high_model = smf.ols(
        "log_transactions ~ post_change + forestalling + post_change:high_exposure + forestalling:high_exposure + C(district) + C(month)",
        data=panel,
    ).fit(cov_type="cluster", cov_kwds={"groups": panel["district"]})
    continuous_model = smf.ols(
        "log_transactions ~ post_change + forestalling + post_change:share_over_300k + forestalling:share_over_300k + C(district) + C(month)",
        data=panel,
    ).fit(cov_type="cluster", cov_kwds={"groups": panel["district"]})
    specs = {
        "high_exposure_indicator": (
            high_model,
            "post_change:high_exposure",
            "forestalling:high_exposure",
        ),
        "continuous_share_over_300k": (
            continuous_model,
            "post_change:share_over_300k",
            "forestalling:share_over_300k",
        ),
    }
    out = {}
    for name, (model, post_term, forestall_term) in specs.items():
        out[name] = {
            "post_term": post_term,
            "post_coef": float(model.params[post_term]),
            "post_pct_effect": pct_from_log_coef(float(model.params[post_term])),
            "post_pvalue": float(model.pvalues[post_term]),
            "forestalling_term": forestall_term,
            "forestalling_coef": float(model.params[forestall_term]),
            "forestalling_pct_effect": pct_from_log_coef(float(model.params[forestall_term])),
            "forestalling_pvalue": float(model.pvalues[forestall_term]),
            "nobs": int(model.nobs),
            "r2": float(model.rsquared),
        }
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    panel, exposure = load_transactions()
    aggregate_rows = aggregate_table(panel)
    models = run_models(panel)

    results = {
        "coverage": {
            "months": [str(m) for m in MONTHS],
            "districts": int(panel["district"].nunique()),
            "observations": int(len(panel)),
            "exposure_definition": "pre-change Jan 2024-Mar 2025 share of Price Paid transactions above GBP300k",
        },
        "exposure_summary": {
            "district_count": int(len(exposure)),
            "share_over_300k_quantiles": {
                str(q): float(exposure["share_over_300k"].quantile(q))
                for q in [0, 1 / 3, 0.5, 2 / 3, 1]
            },
        },
        "aggregate_rows": aggregate_rows,
        "models": models,
    }
    (OUT / "phase5b_panel_exposure_test.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    high = models["high_exposure_indicator"]
    continuous = models["continuous_share_over_300k"]

    md: list[str] = []
    md.append("## Phase 5B Interim Results: Panel Exposure Test")
    md.append("")
    md.append("Updated: 2026-05-26.")
    md.append("")
    md.append("Coverage: HM Land Registry Price Paid Data for England, Jan 2024-Dec 2025. Exposure is measured as each local authority district's Jan 2024-Mar 2025 share of transactions above GBP300k. This is still a cautious descriptive panel test, not a final causal estimate.")
    md.append("")
    md.append(f"Panel: {panel['district'].nunique():,.0f} districts, {len(panel):,.0f} district-month observations.")
    md.append("")
    md.append("### Aggregate Exposure Groups")
    md.append("")
    md.append("| Group | Comparison | Earlier transactions | Later transactions | Change | % change |")
    md.append("| --- | --- | ---: | ---: | ---: | ---: |")
    for row in aggregate_rows:
        md.append(
            f"| {row['group']} | {row['comparison']} | {fmt(row['earlier_transactions'])} | {fmt(row['later_transactions'])} | {fmt(row['change'])} | {fmt_pct(row['pct_change'])} |"
        )
    md.append("")
    md.append("### Fixed-Effects Panel Models")
    md.append("")
    md.append("Model specification: monthly log transaction count is regressed on area fixed effects, calendar-month fixed effects, a Jan-Mar 2025 forestalling-period indicator, an Apr-Dec 2025 post-change indicator, and interactions between those period indicators and exposure.")
    md.append("")
    md.append("| Specification | Post-change exposure coefficient | Approx. % effect | p-value | Forestalling exposure coefficient | Approx. % effect | p-value |")
    md.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    md.append(
        f"| High-exposure indicator, top third vs others | {high['post_coef']:.3f} | {high['post_pct_effect']:.1f}% | {high['post_pvalue']:.3f} | {high['forestalling_coef']:.3f} | {high['forestalling_pct_effect']:.1f}% | {high['forestalling_pvalue']:.3f} |"
    )
    md.append(
        f"| Continuous share over GBP300k, 0-to-1 scale | {continuous['post_coef']:.3f} | {continuous['post_pct_effect']:.1f}% | {continuous['post_pvalue']:.3f} | {continuous['forestalling_coef']:.3f} | {continuous['forestalling_pct_effect']:.1f}% | {continuous['forestalling_pvalue']:.3f} |"
    )
    md.append("")
    md.append("Findings:")
    md.append("")
    md.append("- In simple aggregates, high-exposure districts had a larger Q1 2025 forestalling surge and a larger Apr-Dec 2025 fall than low-exposure districts.")
    md.append(f"- In the fixed-effects indicator model, high-exposure districts had an additional post-change fall of about {high['post_pct_effect']:.1f}% relative to other districts, after area and calendar-month fixed effects. The p-value is {high['post_pvalue']:.3f}.")
    md.append(f"- The continuous exposure model points in the same direction: moving from 0% to 100% pre-change share above GBP300k is associated with a {continuous['post_pct_effect']:.1f}% differential post-change effect. This scale is wider than realistic district-to-district differences, so it should be interpreted directionally.")
    md.append("- These results support the descriptive claim that higher-price areas saw a larger relative post-April 2025 fall in Price Paid transactions, but they do not by themselves identify SDLT as the sole cause.")
    md.append("")
    md.append("Caveats:")
    md.append("")
    md.append("- Price Paid Data is registration-based. Late registrations can still affect 2025, especially late 2025.")
    md.append("- Exposure is proxied by price bands only. Price Paid Data does not identify first-time buyers, HRAD/additional-property buyers, cash buyers, or chain status.")
    md.append("- The model controls for area and calendar-month fixed effects but does not yet include local labour-market conditions, local house-price changes, mortgage availability, or region-specific trends.")
    text = "\n".join(md)
    (OUT / "phase5b_panel_exposure_test.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
