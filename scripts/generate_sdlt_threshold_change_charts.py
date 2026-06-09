# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import json
from pathlib import Path


OUT = Path(__file__).resolve().parents[1] / "outputs" / "wp_charts"


def sliced_tax(price: int, bands: list[tuple[int | None, float]]) -> float:
    tax = 0.0
    lower = 0
    for upper, rate in bands:
        taxable_upper = price if upper is None else min(price, upper)
        if taxable_upper > lower:
            tax += (taxable_upper - lower) * rate
        if upper is not None and price <= upper:
            break
        lower = upper if upper is not None else price
    return tax


STANDARD_PRE_APRIL_2025 = [
    (250_000, 0.00),
    (925_000, 0.05),
    (1_500_000, 0.10),
    (None, 0.12),
]

STANDARD_POST_APRIL_2025 = [
    (125_000, 0.00),
    (250_000, 0.02),
    (925_000, 0.05),
    (1_500_000, 0.10),
    (None, 0.12),
]

FTB_PRE_APRIL_2025 = [
    (425_000, 0.00),
    (625_000, 0.05),
]

FTB_POST_APRIL_2025 = [
    (300_000, 0.00),
    (500_000, 0.05),
]


def standard_sdlt(price: int, post_april_2025: bool) -> float:
    bands = STANDARD_POST_APRIL_2025 if post_april_2025 else STANDARD_PRE_APRIL_2025
    return sliced_tax(price, bands)


def ftb_sdlt(price: int, post_april_2025: bool) -> float:
    if post_april_2025 and price <= 500_000:
        return sliced_tax(price, FTB_POST_APRIL_2025)
    if not post_april_2025 and price <= 625_000:
        return sliced_tax(price, FTB_PRE_APRIL_2025)
    return standard_sdlt(price, post_april_2025)


def price_label(value: int) -> str:
    if value >= 1_000_000:
        return f"£{value / 1_000_000:g}m"
    return f"£{value // 1_000}k"


def base_option(title: str, y_axis_name: str, y_axis_formatter: str) -> dict:
    return {
        "title": {"text": title, "left": "50%", "textAlign": "center", "top": 8},
        "color": ["#2f6f9f", "#8b1a1a"],
        "tooltip": {
            "trigger": "axis",
            "axisPointer": {"type": "line"},
        },
        "legend": {"show": True, "top": 44},
        "grid": {"left": "8%", "right": "6%", "top": 92, "bottom": "14%", "containLabel": True},
        "xAxis": {
            "type": "category",
            "name": "Purchase price",
            "nameLocation": "middle",
            "nameGap": 38,
            "data": [],
            "axisLabel": {"interval": 19},
        },
        "yAxis": {
            "type": "value",
            "name": y_axis_name,
            "axisLabel": {"formatter": y_axis_formatter},
        },
    }


def add_boundary_lines(option: dict) -> None:
    option["series"][0]["markLine"] = {
        "symbol": ["none", "none"],
        "lineStyle": {"color": "#888888", "type": "dotted"},
        "label": {"formatter": "{b}", "color": "#555555"},
        "data": [
            {"name": "£250k", "xAxis": price_label(250_000)},
            {"name": "£300k", "xAxis": price_label(300_000)},
            {"name": "£425k", "xAxis": price_label(425_000)},
            {"name": "£500k", "xAxis": price_label(500_000)},
            {"name": "£625k", "xAxis": price_label(625_000)},
        ],
    }


def write_chart(filename: str, option: dict) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / filename
    path.write_text(json.dumps(option, indent=2), encoding="utf-8")
    return path


def main() -> None:
    prices = list(range(0, 1_000_001, 5_000))
    labels = [price_label(price) for price in prices]

    standard_delta = [
        round(standard_sdlt(price, True) - standard_sdlt(price, False), 2)
        for price in prices
    ]
    ftb_delta = [
        round(ftb_sdlt(price, True) - ftb_sdlt(price, False), 2)
        for price in prices
    ]
    standard_pct = [
        round(delta / price * 100, 3) if price else 0
        for price, delta in zip(prices, standard_delta)
    ]
    ftb_pct = [
        round(delta / price * 100, 3) if price else 0
        for price, delta in zip(prices, ftb_delta)
    ]

    amount = base_option(
        "SDLT increase from April 2025 threshold change",
        "Increase in SDLT",
        "£{value}",
    )
    amount["_tpaTooltip"] = {
        "template": "{name}<br>{series}: {y:£0,0}"
    }
    amount["xAxis"]["data"] = labels
    amount["series"] = [
        {
            "name": "Standard buyer",
            "type": "line",
            "data": standard_delta,
            "symbol": "none",
            "sampling": "lttb",
        },
        {
            "name": "First-time buyer",
            "type": "line",
            "data": ftb_delta,
            "symbol": "none",
            "sampling": "lttb",
        },
    ]
    add_boundary_lines(amount)

    percent = base_option(
        "SDLT increase as a share of purchase price",
        "Increase as % of price",
        "{value}%",
    )
    percent["_tpaTooltip"] = {
        "template": "{name}<br>{series}: {y:0.00}%"
    }
    percent["xAxis"]["data"] = labels
    percent["series"] = [
        {
            "name": "Standard buyer",
            "type": "line",
            "data": standard_pct,
            "symbol": "none",
            "sampling": "lttb",
        },
        {
            "name": "First-time buyer",
            "type": "line",
            "data": ftb_pct,
            "symbol": "none",
            "sampling": "lttb",
        },
    ]
    add_boundary_lines(percent)

    paths = [
        write_chart("sdlt-april-2025-tax-increase-pounds.json", amount),
        write_chart("sdlt-april-2025-tax-increase-percent.json", percent),
    ]
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()
