# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from phase1_reproduce_numbers import DATA, OUT, percent_change


MACRO = DATA / "macroeconomic"

MONTHS = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}

QUOTED_RATE_LABELS = {
    "IUMBV34": "2-year fixed mortgage, 60% LTV",
    "IUMBV37": "2-year fixed mortgage, 75% LTV",
    "IUMBV42": "2-year fixed mortgage, 85% LTV",
    "IUMB482": "2-year fixed mortgage, 90% LTV",
    "IUMTLMV": "Standard variable rate mortgage",
    "IUMZICQ": "3-year fixed mortgage, 75% LTV",
    "IUMZICR": "5-year fixed mortgage, 75% LTV",
}


@dataclass
class MetricRow:
    metric: str
    q1_2024: float | None
    q1_2025: float | None
    q1_2026: float | None
    unit: str
    method: str

    def as_dict(self) -> dict[str, object]:
        return {
            "metric": self.metric,
            "q1_2024": self.q1_2024,
            "q1_2025": self.q1_2025,
            "q1_2026": self.q1_2026,
            "unit": self.unit,
            "method": self.method,
            "change_2026_vs_2025": change(self.q1_2026, self.q1_2025),
            "change_2026_vs_2024": change(self.q1_2026, self.q1_2024),
        }


def change(new: float | None, old: float | None) -> float | None:
    if new is None or old is None:
        return None
    return new - old


def fmt_value(value: float | None, unit: str) -> str:
    if value is None:
        return "n/a"
    if unit == "count":
        return f"{value:,.0f}"
    if unit == "pct":
        return f"{value:.2f}%"
    return f"{value:,.2f}"


def fmt_change(value: float | None, unit: str) -> str:
    if value is None:
        return "n/a"
    if unit == "count":
        return f"{value:,.0f}"
    if unit == "pct":
        return f"{value:+.2f} pp"
    return f"{value:+,.2f}"


def q1_sum(df: pd.DataFrame, year: int, value_col: str) -> float:
    subset = df[(df["date"].dt.year == year) & (df["date"].dt.month <= 3)]
    return float(subset[value_col].sum())


def q1_avg(df: pd.DataFrame, year: int, value_col: str, min_months: int = 3) -> float | None:
    subset = df[(df["date"].dt.year == year) & (df["date"].dt.month <= 3)]
    if subset["date"].dt.month.nunique() < min_months:
        return None
    return float(subset[value_col].mean())


def load_boe_monthly(path: Path, value_col: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["date"] = pd.to_datetime(df["DATE"], dayfirst=True)
    df[value_col] = pd.to_numeric(df[value_col], errors="coerce")
    return df


def load_boe_daily(path: Path, value_col: str) -> pd.DataFrame:
    return load_boe_monthly(path, value_col)


def parse_ons_month(label: object) -> pd.Timestamp | None:
    if not isinstance(label, str):
        return None
    match = re.fullmatch(r"(\d{4}) ([A-Z]{3})", label.strip())
    if not match:
        return None
    year = int(match.group(1))
    month = MONTHS.get(match.group(2))
    if not month:
        return None
    return pd.Timestamp(year=year, month=month, day=1)


def load_ons_monthly(path: Path, value_col: str | None = None) -> pd.DataFrame:
    raw = pd.read_csv(path)
    first = raw.columns[0]
    if value_col is None:
        value_col = raw.columns[1]
    df = raw[[first, value_col]].copy()
    df["date"] = df[first].map(parse_ons_month)
    df = df[df["date"].notna()].copy()
    df["value"] = pd.to_numeric(df[value_col], errors="coerce")
    return df[["date", "value"]].dropna()


def find_awe_column(columns: list[str]) -> str:
    candidates = [
        c
        for c in columns
        if "Real Terms Year on Year three Month Growth" in c
        and "Seasonally Adjusted Regular Pay" in c
        and "Whole Economy" in c
    ]
    if not candidates:
        raise ValueError("Could not find AWE real regular pay three-month growth column")
    return candidates[0]


def latest_months(df: pd.DataFrame, value_col: str, n: int = 4) -> list[dict[str, object]]:
    subset = df.dropna(subset=[value_col]).sort_values("date").tail(n)
    return [
        {"date": row.date.strftime("%Y-%m"), "value": float(getattr(row, value_col))}
        for row in subset.itertuples()
    ]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    approvals = load_boe_monthly(MACRO / "BoE_LPMVTVX_mortgage_approvals_house_purchase_sa.csv", "LPMVTVX")
    bank_rate = load_boe_daily(MACRO / "BoE_IUDBEDR_official_bank_rate.csv", "IUDBEDR")
    quoted = load_boe_monthly(MACRO / "BoE_quoted_mortgage_rates_selected.csv", "IUMBV37")
    unemployment = load_ons_monthly(MACRO / "ONS_MGSX_unemployment_rate_16plus_sa.csv")

    awe_raw = pd.read_csv(MACRO / "ONS_average_weekly_earnings_time_series_EMP.csv")
    awe_col = find_awe_column(list(awe_raw.columns))
    awe = load_ons_monthly(MACRO / "ONS_average_weekly_earnings_time_series_EMP.csv", awe_col)

    metrics = [
        MetricRow(
            "BoE mortgage approvals for house purchase, seasonally adjusted",
            q1_sum(approvals, 2024, "LPMVTVX"),
            q1_sum(approvals, 2025, "LPMVTVX"),
            q1_sum(approvals, 2026, "LPMVTVX"),
            "count",
            "Q1 monthly total",
        ),
        MetricRow(
            "BoE official Bank Rate",
            q1_avg(bank_rate, 2024, "IUDBEDR"),
            q1_avg(bank_rate, 2025, "IUDBEDR"),
            q1_avg(bank_rate, 2026, "IUDBEDR"),
            "pct",
            "Q1 daily average",
        ),
        MetricRow(
            f"BoE quoted rate: {QUOTED_RATE_LABELS['IUMBV37']}",
            q1_avg(quoted, 2024, "IUMBV37"),
            q1_avg(quoted, 2025, "IUMBV37"),
            q1_avg(quoted, 2026, "IUMBV37"),
            "pct",
            "Q1 monthly average",
        ),
        MetricRow(
            "ONS unemployment rate, 16+, seasonally adjusted",
            q1_avg(unemployment, 2024, "value"),
            q1_avg(unemployment, 2025, "value"),
            q1_avg(unemployment, 2026, "value", min_months=2),
            "pct",
            "Q1 monthly average; 2026 uses Jan-Feb because March is not yet in the file",
        ),
        MetricRow(
            "ONS real regular pay growth, whole economy, three-month YoY",
            q1_avg(awe, 2024, "value"),
            q1_avg(awe, 2025, "value"),
            q1_avg(awe, 2026, "value", min_months=2),
            "pct",
            "Q1 monthly average; 2026 uses Jan-Feb because March is not yet in the file",
        ),
    ]

    metric_dicts = [row.as_dict() for row in metrics]
    approval_pct_2026_vs_2025 = percent_change(metrics[0].q1_2026, metrics[0].q1_2025)
    approval_pct_2026_vs_2024 = percent_change(metrics[0].q1_2026, metrics[0].q1_2024)

    results = {
        "metrics": metric_dicts,
        "quoted_rate_labels": QUOTED_RATE_LABELS,
        "latest_months": {
            "mortgage_approvals": latest_months(approvals, "LPMVTVX"),
            "bank_rate": latest_months(bank_rate, "IUDBEDR"),
            "quoted_2y_75_ltv": latest_months(quoted, "IUMBV37"),
            "unemployment": latest_months(unemployment, "value"),
            "real_regular_pay_growth": latest_months(awe, "value"),
        },
    }
    (OUT / "phase7_market_context.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    md: list[str] = []
    md.append("## Phase 7 Interim Results: Current Market Context")
    md.append("")
    md.append("Updated: 2026-05-26.")
    md.append("")
    md.append("This is context for interpreting the transaction fall, not a causal estimate.")
    md.append("")
    md.append("| Metric | Q1 2024 | Q1 2025 | Q1 2026 | 2026 vs 2025 | 2026 vs 2024 | Method |")
    md.append("| --- | ---: | ---: | ---: | ---: | ---: | --- |")
    for row in metrics:
        d = row.as_dict()
        md.append(
            f"| {row.metric} | {fmt_value(row.q1_2024, row.unit)} | {fmt_value(row.q1_2025, row.unit)} | {fmt_value(row.q1_2026, row.unit)} | {fmt_change(d['change_2026_vs_2025'], row.unit)} | {fmt_change(d['change_2026_vs_2024'], row.unit)} | {row.method} |"
        )
    md.append("")
    md.append("Findings:")
    md.append("")
    md.append(f"- BoE mortgage approvals for house purchase were {approval_pct_2026_vs_2025:.1f}% lower in Q1 2026 than Q1 2025, but {approval_pct_2026_vs_2024:.1f}% above Q1 2024. This mirrors the broader point that Q1 2025 was an elevated comparator.")
    md.append("- Bank Rate and selected quoted mortgage rates were lower in Q1 2026 than Q1 2025, so interest rates alone do not explain the year-on-year fall in completions.")
    md.append("- The unemployment rate was higher in early 2026 than in Q1 2025, which could independently weaken housing demand.")
    md.append("- Real regular pay growth remained positive in early 2026, which points in the opposite direction and could support affordability.")
    md.append("- The macro indicators are mixed rather than uniformly weak: mortgage rates were lower than in Q1 2025, while unemployment was higher.")
    md.append("")
    md.append("Caveats:")
    md.append("")
    md.append("- Mortgage approvals are not completions and may lead completed transaction data by several months.")
    md.append("- The BoE quoted-rate file contains selected series only; this phase uses the 2-year fixed 75% LTV owner-occupied rate as a representative mortgage-rate indicator.")
    md.append("- Unemployment and earnings files are available only to February 2026 in the downloaded ONS files, so the 2026 Q1 figures use January-February averages.")
    text = "\n".join(md)
    (OUT / "phase7_market_context.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
