# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import matplotlib.pyplot as plt

from phase1_reproduce_numbers import (
    DATA,
    OUT,
    find_table,
    month_key,
    ods_sheet_rows,
    parse_number,
    percent_change,
    read_ons_mm9f,
    row_map,
)


MONTH_ORDER = {
    "January": 1,
    "February": 2,
    "March": 3,
    "April": 4,
    "May": 5,
    "June": 6,
    "July": 7,
    "August": 8,
    "September": 9,
    "October": 10,
    "November": 11,
    "December": 12,
}
MONTH_ABBR = {v: k[:3].upper() for k, v in MONTH_ORDER.items()}


def parse_month_year(label: str) -> datetime | None:
    label = label.split("[", 1)[0].strip()
    parts = label.split()
    if len(parts) != 2 or parts[0] not in MONTH_ORDER:
        return None
    return datetime(int(parts[1]), MONTH_ORDER[parts[0]], 1)


def hmrc_sdlt_monthly() -> dict[datetime, float]:
    path = DATA / "hmrc" / "NS_Table_hmrc_tax_receipts_nics_apr_2026.ods"
    rows = ods_sheet_rows(path, "Receipts_Monthly")
    headers, data_rows = find_table(rows, "Table 1 HMRC Receipts by month")
    idx = headers.index("Stamp Duty Land Tax")
    out: dict[datetime, float] = {}
    for row in data_rows:
        if not row:
            continue
        dt = parse_month_year(row[0])
        if dt is None or idx >= len(row):
            continue
        val = parse_number(row[idx])
        if val is not None:
            out[dt] = val
    return out


def ons_mm9f_monthly() -> dict[datetime, float]:
    raw = read_ons_mm9f()
    out: dict[datetime, float] = {}
    for key, value in raw.items():
        year_s, mon = key.split()
        month_no = {v: k for k, v in MONTH_ABBR.items()}[mon]
        out[datetime(int(year_s), month_no, 1)] = value
    return out


def mpt_uk_residential_monthly() -> dict[datetime, dict[str, float]]:
    path = DATA / "hmrc" / "MPT_Tab_Apr_26_monthly_property_transactions.ods"
    rows = ods_sheet_rows(path, "Residential_monthly")
    headers, data_rows = find_table(rows, "Month and year")
    uk_idx = headers.index("UK")
    sa_idx = headers.index("UK (seasonally adjusted)")
    out: dict[datetime, dict[str, float]] = {}
    for row in data_rows:
        if not row:
            continue
        dt = parse_month_year(row[0])
        if dt is None:
            continue
        uk = parse_number(row[uk_idx]) if uk_idx < len(row) else None
        sa = parse_number(row[sa_idx]) if sa_idx < len(row) else None
        if uk is not None and sa is not None:
            out[dt] = {"UK": uk, "UK_sa": sa}
    return out


def seasonal_baseline(series: dict[datetime, float], month: int, years: list[int]) -> float:
    values = [v for dt, v in series.items() if dt.month == month and dt.year in years]
    return sum(values) / len(values)


def jan_to_apr(series: dict[datetime, float], year: int) -> float:
    return sum(v for dt, v in series.items() if dt.year == year and 1 <= dt.month <= 4)


def q1(series: dict[datetime, float], year: int) -> float:
    return sum(v for dt, v in series.items() if dt.year == year and 1 <= dt.month <= 3)


def plot_series(
    path: Path,
    title: str,
    ylabel: str,
    series: dict[datetime, float],
    start: datetime,
    end: datetime,
) -> None:
    items = [(dt, value) for dt, value in sorted(series.items()) if start <= dt <= end]
    xs = [dt for dt, _ in items]
    ys = [value for _, value in items]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(xs, ys, marker="o", linewidth=1.6)
    ax.axvline(datetime(2025, 4, 1), color="#8b0000", linestyle="--", linewidth=1.2)
    ax.text(datetime(2025, 4, 1), max(ys) * 0.96, "1 Apr 2025\nthreshold change", color="#8b0000", ha="left", va="top")
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.grid(True, alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def fmt(value: float) -> str:
    return f"{value:,.0f}"


def pct(new: float, old: float) -> str:
    return f"{percent_change(new, old):.1f}%"


def make_markdown(results: dict[str, object]) -> str:
    lines: list[str] = []
    lines.append("## Phase 2 Results: Forestalling Effect")
    lines.append("")
    lines.append("Updated: 2026-05-26.")
    lines.append("")
    lines.append("### Monthly Spike and Drop")
    lines.append("")
    lines.append("| Metric | March 2024 | March 2025 | March 2026 | March 2025 vs 2024 | March 2026 vs 2025 |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
    for row in results["march_rows"]:
        lines.append(
            f"| {row['metric']} | {row['mar_2024']} | {row['mar_2025']} | {row['mar_2026']} | {row['mar_2025_vs_2024']} | {row['mar_2026_vs_2025']} |"
        )
    lines.append("")
    lines.append("| Metric | April 2024 | April 2025 | April 2026 | April 2025 vs 2024 | April 2026 vs 2025 |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
    for row in results["april_rows"]:
        lines.append(
            f"| {row['metric']} | {row['apr_2024']} | {row['apr_2025']} | {row['apr_2026']} | {row['apr_2025_vs_2024']} | {row['apr_2026_vs_2025']} |"
        )
    lines.append("")
    lines.append("### Wider Comparators")
    lines.append("")
    lines.append("| Metric | 2024 comparator | 2025 affected period | 2026 period | 2026 vs 2024 | 2026 vs 2025 |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
    for row in results["period_rows"]:
        lines.append(
            f"| {row['metric']} | {row['v2024']} | {row['v2025']} | {row['v2026']} | {row['pct_2026_vs_2024']} | {row['pct_2026_vs_2025']} |"
        )
    lines.append("")
    lines.append("Finding:")
    lines.append("")
    lines.append("- The HMRC SDLT receipts series shows a clear March 2025 spike: GBP1.408bn in March 2025 vs GBP864m in March 2024 and GBP1.157bn in March 2026.")
    lines.append("- HMRC UK residential transactions show a larger spike: 165,690 non-seasonally adjusted transactions in March 2025 vs 87,170 in March 2024 and 101,070 in March 2026.")
    lines.append("- April 2025 then falls sharply in transactions: 56,940, compared with 83,050 in April 2024. This is consistent with transactions being brought forward before 1 April 2025.")
    lines.append("- Q1 2026 transactions are still above Q1 2024, despite being far below Q1 2025. That supports the view that the Telegraph's Q1 2025 baseline is distorted.")
    lines.append("")
    lines.append("Charts:")
    lines.append("")
    lines.append("- `code/outputs/hmrc_sdlt_receipts_monthly_2023_2026.png`")
    lines.append("- `code/outputs/hmrc_uk_residential_transactions_monthly_2023_2026.png`")
    return "\n".join(lines)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sdlt = hmrc_sdlt_monthly()
    ons = ons_mm9f_monthly()
    mpt = mpt_uk_residential_monthly()
    mpt_uk = {dt: values["UK"] for dt, values in mpt.items()}
    mpt_uk_sa = {dt: values["UK_sa"] for dt, values in mpt.items()}

    plot_series(
        OUT / "hmrc_sdlt_receipts_monthly_2023_2026.png",
        "HMRC Stamp Duty Land Tax cash receipts, monthly",
        "GBP million",
        sdlt,
        datetime(2023, 1, 1),
        datetime(2026, 4, 1),
    )
    plot_series(
        OUT / "hmrc_uk_residential_transactions_monthly_2023_2026.png",
        "HMRC UK residential property transactions, monthly",
        "Transactions",
        mpt_uk,
        datetime(2023, 1, 1),
        datetime(2026, 3, 1),
    )

    def val(series: dict[datetime, float], year: int, month: int) -> float:
        return series[datetime(year, month, 1)]

    metrics = [
        ("HMRC SDLT receipts, GBPm", sdlt),
        ("ONS MM9F land/property stamp duty, GBPm", ons),
        ("HMRC UK residential transactions", mpt_uk),
        ("HMRC UK residential transactions, SA", mpt_uk_sa),
    ]
    march_rows = []
    april_rows = []
    for name, series in metrics:
        if all(datetime(y, 3, 1) in series for y in (2024, 2025, 2026)):
            v2024, v2025, v2026 = [val(series, y, 3) for y in (2024, 2025, 2026)]
            march_rows.append(
                {
                    "metric": name,
                    "mar_2024": fmt(v2024),
                    "mar_2025": fmt(v2025),
                    "mar_2026": fmt(v2026),
                    "mar_2025_vs_2024": pct(v2025, v2024),
                    "mar_2026_vs_2025": pct(v2026, v2025),
                }
            )
        if all(datetime(y, 4, 1) in series for y in (2024, 2025, 2026)):
            v2024, v2025, v2026 = [val(series, y, 4) for y in (2024, 2025, 2026)]
            april_rows.append(
                {
                    "metric": name,
                    "apr_2024": fmt(v2024),
                    "apr_2025": fmt(v2025),
                    "apr_2026": fmt(v2026),
                    "apr_2025_vs_2024": pct(v2025, v2024),
                    "apr_2026_vs_2025": pct(v2026, v2025),
                }
            )

    period_rows = [
        {
            "metric": "HMRC SDLT receipts Jan-Apr, GBPm",
            "v2024": fmt(jan_to_apr(sdlt, 2024)),
            "v2025": fmt(jan_to_apr(sdlt, 2025)),
            "v2026": fmt(jan_to_apr(sdlt, 2026)),
            "pct_2026_vs_2024": pct(jan_to_apr(sdlt, 2026), jan_to_apr(sdlt, 2024)),
            "pct_2026_vs_2025": pct(jan_to_apr(sdlt, 2026), jan_to_apr(sdlt, 2025)),
        },
        {
            "metric": "ONS MM9F receipts Jan-Apr, GBPm",
            "v2024": fmt(jan_to_apr(ons, 2024)),
            "v2025": fmt(jan_to_apr(ons, 2025)),
            "v2026": fmt(jan_to_apr(ons, 2026)),
            "pct_2026_vs_2024": pct(jan_to_apr(ons, 2026), jan_to_apr(ons, 2024)),
            "pct_2026_vs_2025": pct(jan_to_apr(ons, 2026), jan_to_apr(ons, 2025)),
        },
        {
            "metric": "HMRC UK residential transactions Q1",
            "v2024": fmt(q1(mpt_uk, 2024)),
            "v2025": fmt(q1(mpt_uk, 2025)),
            "v2026": fmt(q1(mpt_uk, 2026)),
            "pct_2026_vs_2024": pct(q1(mpt_uk, 2026), q1(mpt_uk, 2024)),
            "pct_2026_vs_2025": pct(q1(mpt_uk, 2026), q1(mpt_uk, 2025)),
        },
        {
            "metric": "HMRC UK residential transactions Q1, SA",
            "v2024": fmt(q1(mpt_uk_sa, 2024)),
            "v2025": fmt(q1(mpt_uk_sa, 2025)),
            "v2026": fmt(q1(mpt_uk_sa, 2026)),
            "pct_2026_vs_2024": pct(q1(mpt_uk_sa, 2026), q1(mpt_uk_sa, 2024)),
            "pct_2026_vs_2025": pct(q1(mpt_uk_sa, 2026), q1(mpt_uk_sa, 2025)),
        },
    ]

    results = {
        "march_rows": march_rows,
        "april_rows": april_rows,
        "period_rows": period_rows,
    }
    (OUT / "phase2_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    md = make_markdown(results)
    (OUT / "phase2_results.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
