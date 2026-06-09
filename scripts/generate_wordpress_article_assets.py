# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

from phase1_reproduce_numbers import DATA, OUT, find_table, ods_sheet_rows, parse_number
from phase2_forestalling import hmrc_sdlt_monthly, parse_month_year


CHART_DIR = OUT / "wp_charts"
ACTUAL_TRANSACTION_COLOR = "#2f6f9f"
THEORY_TRANSACTION_COLOR = "#666666"
MODELLED_INCREASE_COLOR = "#2f9e44"
POST_CHANGE_ACTUAL_TRANSACTION_COLOR = "#8b1a1a"
APRIL_2025_SIMPLE_DRAG = 3.2
FORESTALLING_PAYBACK_DECAY = 0.7
OLD_STANDARD_BANDS = [(250_000, 0.00), (925_000, 0.05), (1_500_000, 0.10), (None, 0.12)]
NEW_STANDARD_BANDS = [(125_000, 0.00), (250_000, 0.02), (925_000, 0.05), (1_500_000, 0.10), (None, 0.12)]


def write_chart(name: str, option: dict) -> Path:
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    path = CHART_DIR / name
    path.write_text(json.dumps(option, indent=2), encoding="utf-8")
    return path


def mpt_england_ni_monthly() -> dict[datetime, float]:
    rows = ods_sheet_rows(DATA / "hmrc" / "MPT_Tab_Apr_26_monthly_property_transactions.ods", "Residential_monthly")
    headers, data_rows = find_table(rows, "Month and year")
    england_idx = headers.index("England")
    ni_idx = headers.index("Northern Ireland")
    out: dict[datetime, float] = {}
    for row in data_rows:
        if not row:
            continue
        dt = parse_month_year(row[0])
        if dt is None:
            continue
        england = parse_number(row[england_idx]) if england_idx < len(row) else None
        ni = parse_number(row[ni_idx]) if ni_idx < len(row) else None
        if england is not None and ni is not None:
            out[dt] = england + ni
    return out


def month_label(dt: datetime) -> str:
    return dt.strftime("%b %Y")


def point_data(labels: list[str], values: list[float | int | None]) -> list[list[str | float | int]]:
    return [[label, value] for label, value in zip(labels, values) if value is not None]


def projection_chart_months() -> list[datetime]:
    return [datetime(2024, m, 1) for m in range(1, 13)] + [datetime(2025, m, 1) for m in range(1, 13)] + [
        datetime(2026, m, 1) for m in range(1, 4)
    ]


def sept_2021_analogue_spike(series: dict[datetime, float]) -> float:
    sep_2021 = series[datetime(2021, 9, 1)]
    same_month_baseline = (series[datetime(2020, 9, 1)] + series[datetime(2022, 9, 1)]) / 2
    return sep_2021 - same_month_baseline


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


def monthly_standard_threshold_ratios() -> dict[int, float]:
    monthly: dict[int, dict[str, float]] = {month: {"old": 0.0, "new": 0.0} for month in range(1, 13)}
    with (DATA / "price_paid" / "pp-2024.csv").open(newline="", encoding="utf-8") as f:
        for row in csv.reader(f):
            try:
                price = int(row[1])
                dt = datetime.strptime(row[2][:10], "%Y-%m-%d")
            except (ValueError, IndexError):
                continue
            monthly[dt.month]["old"] += band_tax(price, OLD_STANDARD_BANDS)
            monthly[dt.month]["new"] += band_tax(price, NEW_STANDARD_BANDS)
    return {month: values["new"] / values["old"] for month, values in monthly.items() if values["old"]}


def forestalling_payback_by_month(spike: float) -> dict[int, float]:
    months = list(range(4, 13))
    raw_weights = [FORESTALLING_PAYBACK_DECAY ** idx for idx, _month in enumerate(months)]
    total_weight = sum(raw_weights)
    return {month: spike * raw_weight / total_weight for month, raw_weight in zip(months, raw_weights)}


def simple_projection_with_march_spike(series: dict[datetime, float], months: list[datetime]) -> list[int | None]:
    spike = sept_2021_analogue_spike(series)
    payback_by_month = forestalling_payback_by_month(spike)
    march_spike_projection = round(series[datetime(2024, 3, 1)] + spike)
    projection = []
    for dt in months:
        if dt < datetime(2025, 2, 1):
            projection.append(None)
        elif dt == datetime(2025, 2, 1):
            projection.append(round(series[dt]))
        elif dt == datetime(2025, 3, 1):
            projection.append(march_spike_projection)
        else:
            baseline_after_forestalling = series[datetime(2024, dt.month, 1)] - payback_by_month.get(dt.month, 0)
            projection.append(round(baseline_after_forestalling * 0.968))
    return projection


def simple_projection_no_increase(series: dict[datetime, float], months: list[datetime]) -> list[int | None]:
    projection = []
    for dt in months:
        if dt < datetime(2025, 2, 1):
            projection.append(None)
        elif dt == datetime(2025, 2, 1):
            projection.append(round(series[dt]))
        else:
            projection.append(round(series[datetime(2024, dt.month, 1)]))
    return projection


def projected_receipts_series(
    receipts: dict[datetime, float],
    transactions: dict[datetime, float],
    months: list[datetime],
) -> list[float | None]:
    threshold_ratios = monthly_standard_threshold_ratios()
    transaction_projection = simple_projection_with_march_spike(transactions, months)
    projected_receipts = []
    for dt, projected_transactions in zip(months, transaction_projection):
        if dt < datetime(2025, 2, 1):
            projected_receipts.append(None)
        elif dt == datetime(2025, 2, 1):
            projected_receipts.append(round(receipts[dt], 1))
        else:
            base_month = datetime(2024, dt.month, 1)
            old_receipts_per_transaction_m = receipts[base_month] / transactions[base_month]
            old_threshold_receipts = projected_transactions * old_receipts_per_transaction_m
            threshold_ratio = 1.0 if dt == datetime(2025, 3, 1) else threshold_ratios[dt.month]
            projected_receipts.append(round(old_threshold_receipts * threshold_ratio, 1))
    return projected_receipts


def base_chart(title: str) -> dict:
    return {
        "title": {"text": title, "left": "50%", "textAlign": "center", "top": 8},
        "tooltip": {"trigger": "axis", "confine": True},
        "legend": {"show": True, "top": 44},
        "grid": {"left": "7%", "right": "6%", "top": 92, "bottom": "14%", "containLabel": True},
    }


def theory_projection_chart() -> Path:
    series = mpt_england_ni_monthly()
    months = projection_chart_months()
    labels = [month_label(dt) for dt in months]
    # Exclude March 2025: it is distorted by forestalling and is not representative
    # of pre-change behaviour, so it should not appear on the "actual before the change" line.
    actual_to_feb_2025 = [series.get(dt) if dt <= datetime(2025, 2, 1) else None for dt in months]
    projection = simple_projection_with_march_spike(series, months)
    no_increase_projection = simple_projection_no_increase(series, months)
    option = base_chart(
        "England and Northern Ireland residential transactions: theory-only projection",
    )
    option.update(
        {
            "color": [ACTUAL_TRANSACTION_COLOR, ACTUAL_TRANSACTION_COLOR, MODELLED_INCREASE_COLOR],
            "_tpaTooltip": {
                "header": "{name}",
                "template": "{series}: {y:0,0} transactions",
                "skipNull": True,
            },
            "xAxis": {"type": "category", "data": labels},
            "yAxis": {"type": "value", "axisLabel": {"formatter": "{value}"}},
            "series": [
                {"name": "Actual", "type": "line", "connectNulls": False, "data": point_data(labels, actual_to_feb_2025), "encode": {"x": 0, "y": 1}, "symbolSize": 6},
                {"name": "Modelled (if no increase)", "type": "line", "connectNulls": False, "data": point_data(labels, no_increase_projection), "encode": {"x": 0, "y": 1}, "lineStyle": {"type": "dashed"}, "symbolSize": 6},
                {"name": "Modelled (with increase)", "type": "line", "connectNulls": False, "data": point_data(labels, projection), "encode": {"x": 0, "y": 1}, "lineStyle": {"type": "dashed"}, "symbolSize": 6},
            ],
        }
    )
    return write_chart("sdlt-theory-projection-transactions.json", option)


def theory_vs_actual_chart() -> Path:
    series = mpt_england_ni_monthly()
    months = projection_chart_months()
    labels = [month_label(dt) for dt in months]
    actual_to_feb_2025 = [series.get(dt) if dt <= datetime(2025, 2, 1) else None for dt in months]
    projection = simple_projection_with_march_spike(series, months)
    no_increase_projection = simple_projection_no_increase(series, months)
    actual_after_change = []
    for dt in months:
        # Include February as an anchor so the actual traces meet visually.
        if dt < datetime(2025, 2, 1):
            actual_after_change.append(None)
        else:
            actual_after_change.append(series.get(dt))
    option = base_chart(
        "Theory projection compared with what happened",
    )
    option.update(
        {
            "color": [
                ACTUAL_TRANSACTION_COLOR,
                ACTUAL_TRANSACTION_COLOR,
                MODELLED_INCREASE_COLOR,
                POST_CHANGE_ACTUAL_TRANSACTION_COLOR,
            ],
            "_tpaTooltip": {
                "header": "{name}",
                "template": "{series}: {y:0,0} transactions",
                "skipNull": True,
            },
            "xAxis": {"type": "category", "data": labels},
            "yAxis": {"type": "value", "axisLabel": {"formatter": "{value}"}},
            "series": [
                {
                    "name": "Actual to February 2025",
                    "type": "line",
                    "connectNulls": False,
                    "data": point_data(labels, actual_to_feb_2025),
                    "encode": {"x": 0, "y": 1},
                    "symbolSize": 6,
                },
                {
                    "name": "Modelled, no increase",
                    "type": "line",
                    "connectNulls": False,
                    "data": point_data(labels, no_increase_projection),
                    "encode": {"x": 0, "y": 1},
                    "lineStyle": {"type": "dashed"},
                    "symbolSize": 6,
                },
                {
                    "name": "Modelled, with increase",
                    "type": "line",
                    "connectNulls": False,
                    "data": point_data(labels, projection),
                    "encode": {"x": 0, "y": 1},
                    "lineStyle": {"type": "dashed"},
                    "symbolSize": 6,
                },
                {
                    "name": "Actual from March 2025",
                    "type": "line",
                    "connectNulls": False,
                    "data": point_data(labels, actual_after_change),
                    "encode": {"x": 0, "y": 1},
                    "lineStyle": {"width": 3},
                    "symbolSize": 6,
                },
            ],
        }
    )
    return write_chart("sdlt-theory-vs-actual-transactions.json", option)


def receipts_projection_chart() -> Path:
    receipts = hmrc_sdlt_monthly()
    transactions = mpt_england_ni_monthly()
    months = projection_chart_months()
    labels = [month_label(dt) for dt in months]
    actual_to_feb_2025 = [receipts.get(dt) if dt <= datetime(2025, 2, 1) else None for dt in months]
    projected_receipts = projected_receipts_series(receipts, transactions, months)

    option = base_chart(
        "HMRC SDLT cash receipts: theory-only projection",
    )
    option.update(
        {
            "color": [ACTUAL_TRANSACTION_COLOR, MODELLED_INCREASE_COLOR],
            "_tpaTooltip": {"template": "{name}<br>{series}: £{y:0,0}m"},
            "xAxis": {"type": "category", "data": labels},
            "yAxis": {"type": "value", "axisLabel": {"formatter": "£{value}m"}},
            "series": [
                {
                    "name": "Actual",
                    "type": "line",
                    "connectNulls": False,
                    "data": point_data(labels, actual_to_feb_2025),
                    "encode": {"x": 0, "y": 1},
                    "symbolSize": 6,
                },
                {
                    "name": "Modelled, with increase",
                    "type": "line",
                    "connectNulls": False,
                    "data": point_data(labels, projected_receipts),
                    "encode": {"x": 0, "y": 1},
                    "lineStyle": {"type": "dashed"},
                    "symbolSize": 6,
                },
            ],
        }
    )
    return write_chart("sdlt-theory-projection-receipts.json", option)


def receipts_vs_actual_chart() -> Path:
    receipts = hmrc_sdlt_monthly()
    transactions = mpt_england_ni_monthly()
    months = projection_chart_months()
    labels = [month_label(dt) for dt in months]
    actual_to_feb_2025 = [receipts.get(dt) if dt <= datetime(2025, 2, 1) else None for dt in months]
    projected_receipts = projected_receipts_series(receipts, transactions, months)
    actual_after_change = [receipts.get(dt) if dt >= datetime(2025, 2, 1) else None for dt in months]

    option = base_chart(
        "HMRC SDLT cash receipts: projection compared with what happened",
    )
    option.update(
        {
            "color": [
                ACTUAL_TRANSACTION_COLOR,
                MODELLED_INCREASE_COLOR,
                POST_CHANGE_ACTUAL_TRANSACTION_COLOR,
            ],
            "_tpaTooltip": {"header": "{name}", "template": "{series}: {y:£0,0}m", "skipNull": True},
            "xAxis": {"type": "category", "data": labels},
            "yAxis": {"type": "value", "axisLabel": {"formatter": "£{value}m"}},
            "series": [
                {
                    "name": "Actual to February 2025",
                    "type": "line",
                    "connectNulls": False,
                    "data": point_data(labels, actual_to_feb_2025),
                    "encode": {"x": 0, "y": 1},
                    "symbolSize": 6,
                },
                {
                    "name": "Modelled, with increase",
                    "type": "line",
                    "connectNulls": False,
                    "data": point_data(labels, projected_receipts),
                    "encode": {"x": 0, "y": 1},
                    "lineStyle": {"type": "dashed"},
                    "symbolSize": 6,
                },
                {
                    "name": "Actual from March 2025",
                    "type": "line",
                    "connectNulls": False,
                    "data": point_data(labels, actual_after_change),
                    "encode": {"x": 0, "y": 1},
                    "lineStyle": {"width": 3},
                    "symbolSize": 6,
                },
            ],
        }
    )
    return write_chart("sdlt-theory-vs-actual-receipts.json", option)


def main() -> None:
    paths = [
        theory_projection_chart(),
        theory_vs_actual_chart(),
        receipts_projection_chart(),
        receipts_vs_actual_chart(),
    ]
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()
