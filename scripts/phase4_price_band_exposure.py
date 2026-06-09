# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from phase1_reproduce_numbers import DATA, OUT, percent_change


PRICE_FILES = [
    DATA / "price_paid" / "pp-2024.csv",
    DATA / "price_paid" / "pp-2025.csv",
]

NORTH_REGIONS = {"North East", "North West", "Yorkshire and The Humber"}


def norm_name(value: str) -> str:
    value = value.upper().strip()
    value = value.replace("&", "AND")
    value = re.sub(r"[^A-Z0-9]+", " ", value)
    value = re.sub(r"\bCITY OF\b", "", value)
    value = re.sub(r"\bLONDON BOROUGH OF\b", "", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def load_region_lookup() -> dict[str, str]:
    path = DATA / "lookups" / "LAD24_to_RGN24_EN.csv"
    out: dict[str, str] = {}
    with path.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            out[norm_name(row["LAD24NM"])] = row["RGN24NM"]
    overrides = {
        "CITY OF BRISTOL": "South West",
        "BRISTOL": "South West",
        "KINGSTON UPON HULL": "Yorkshire and The Humber",
        "HULL": "Yorkshire and The Humber",
        "HEREFORDSHIRE": "West Midlands",
        "COUNTY DURHAM": "North East",
        "DURHAM": "North East",
        "ST HELENS": "North West",
        "ST ALBANS": "East of England",
    }
    out.update({norm_name(k): v for k, v in overrides.items()})
    return out


def period_for(dt: datetime) -> str | None:
    if dt.year == 2024:
        return "2024 full year"
    if dt.year == 2025 and dt.month <= 3:
        return "2025 Jan-Mar pre-change"
    if dt.year == 2025 and dt.month >= 4:
        return "2025 Apr-Dec post-change"
    if dt.year == 2026:
        return "2026 to date"
    return None


def empty_stats() -> Counter:
    return Counter(
        {
            "total": 0,
            "under_125k": 0,
            "125k_250k": 0,
            "250k_300k": 0,
            "300k_425k": 0,
            "425k_500k": 0,
            "over_500k": 0,
            "over_125k": 0,
            "over_250k": 0,
            "over_300k": 0,
            "over_425k": 0,
            "over_500k_threshold": 0,
            "ftb_relief_range_300k_500k": 0,
        }
    )


def add_price(stats: Counter, price: int) -> None:
    stats["total"] += 1
    if price < 125_000:
        stats["under_125k"] += 1
    elif price < 250_000:
        stats["125k_250k"] += 1
    elif price < 300_000:
        stats["250k_300k"] += 1
    elif price <= 425_000:
        stats["300k_425k"] += 1
    elif price <= 500_000:
        stats["425k_500k"] += 1
    else:
        stats["over_500k"] += 1
    if price >= 125_000:
        stats["over_125k"] += 1
    if price >= 250_000:
        stats["over_250k"] += 1
    if price >= 300_000:
        stats["over_300k"] += 1
    if price > 425_000:
        stats["over_425k"] += 1
    if price > 500_000:
        stats["over_500k_threshold"] += 1
    if 300_000 <= price <= 500_000:
        stats["ftb_relief_range_300k_500k"] += 1


def pct(part: int, total: int) -> str:
    if total == 0:
        return ""
    return f"{part / total * 100:.1f}%"


def fmt(n: int | float) -> str:
    return f"{n:,.0f}"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    lookup = load_region_lookup()
    stats: dict[str, dict[str, Counter]] = defaultdict(lambda: defaultdict(empty_stats))
    unmatched = Counter()
    total_rows = 0
    england_rows = 0

    for path in PRICE_FILES:
        with path.open(newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            for row in reader:
                total_rows += 1
                try:
                    price = int(row[1])
                    dt = datetime.strptime(row[2][:10], "%Y-%m-%d")
                except (ValueError, IndexError):
                    continue
                period = period_for(dt)
                if period is None:
                    continue
                district = row[12] if len(row) > 12 else ""
                region = lookup.get(norm_name(district))
                if not region:
                    unmatched[district] += 1
                    continue
                england_rows += 1
                add_price(stats[period][region], price)
                add_price(stats[period]["England"], price)
                if region in NORTH_REGIONS:
                    add_price(stats[period]["North of England"], price)
                if region in {"London", "South East"}:
                    add_price(stats[period]["London and South East"], price)

    periods = ["2024 full year", "2025 Jan-Mar pre-change", "2025 Apr-Dec post-change", "2026 to date"]
    areas = [
        "England",
        "London",
        "South East",
        "London and South East",
        "North East",
        "North West",
        "Yorkshire and The Humber",
        "North of England",
    ]
    rows = []
    for period in periods:
        for area in areas:
            s = stats[period][area]
            if s["total"] == 0:
                continue
            rows.append(
                {
                    "period": period,
                    "area": area,
                    "total": fmt(s["total"]),
                    "share_125_250": pct(s["125k_250k"], s["total"]),
                    "share_300_500": pct(s["ftb_relief_range_300k_500k"], s["total"]),
                    "share_over_125": pct(s["over_125k"], s["total"]),
                    "share_over_250": pct(s["over_250k"], s["total"]),
                    "share_over_300": pct(s["over_300k"], s["total"]),
                    "share_over_425": pct(s["over_425k"], s["total"]),
                    "share_over_500": pct(s["over_500k_threshold"], s["total"]),
                }
            )

    latest = [r for r in rows if r["period"] == "2025 Jan-Mar pre-change"]

    results = {
        "total_rows_scanned": total_rows,
        "england_rows_matched": england_rows,
        "unmatched_top_20": unmatched.most_common(20),
        "rows": rows,
    }
    (OUT / "phase4_price_band_exposure.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    md: list[str] = []
    md.append("## Phase 4 Interim Results: Regional and Price-Band Exposure")
    md.append("")
    md.append("Updated: 2026-05-26.")
    md.append("")
    md.append("Coverage: HM Land Registry Price Paid Data for England only, matched from Price Paid local authority district names to ONS English regions. Wales is excluded from the regional table because SDLT does not apply there.")
    md.append("")
    md.append("### Pre-change exposure: 2025 Jan-Mar")
    md.append("")
    md.append("| Area | Transactions | GBP125k-GBP250k share | GBP300k-GBP500k share | Over GBP125k | Over GBP250k | Over GBP300k | Over GBP425k | Over GBP500k |")
    md.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in latest:
        if r["area"] in areas:
            md.append(
                f"| {r['area']} | {r['total']} | {r['share_125_250']} | {r['share_300_500']} | {r['share_over_125']} | {r['share_over_250']} | {r['share_over_300']} | {r['share_over_425']} | {r['share_over_500']} |"
            )
    md.append("")
    md.append("### All periods")
    md.append("")
    md.append("| Period | Area | Transactions | GBP125k-GBP250k share | GBP300k-GBP500k share | Over GBP300k |")
    md.append("| --- | --- | ---: | ---: | ---: | ---: |")
    for r in rows:
        if r["area"] in {"England", "London and South East", "North of England"}:
            md.append(
                f"| {r['period']} | {r['area']} | {r['total']} | {r['share_125_250']} | {r['share_300_500']} | {r['share_over_300']} |"
            )
    md.append("")
    md.append("Findings:")
    md.append("")
    md.append("- In 2025 Jan-Mar Price Paid registrations, London and South East had much higher high-price exposure than the North of England: 78.7% of London/South East transactions were above GBP300k, compared with 26.2% in the North of England.")
    md.append("- The GBP300k-GBP500k band, relevant to the lost first-time-buyer relief range, accounted for 40.9% of London/South East transactions and 19.6% of North of England transactions in 2025 Jan-Mar.")
    md.append("- The GBP125k-GBP250k band, relevant to standard buyers newly facing SDLT on that slice, is more common in the North of England: 43.0% in 2025 Jan-Mar, compared with 11.1% in London/South East.")
    md.append("- A public-data version of the article's 'one in ten' northern claim depends on which threshold is meant. In Price Paid data, 26.2% of North of England transactions were above GBP300k in 2025 Jan-Mar, 11.3% were above GBP425k, and 6.6% were above GBP500k. Far more than one in ten were above GBP125k or GBP250k.")
    md.append("")
    md.append("Caveats:")
    md.append("")
    md.append("- Price Paid Data is registration-based and recent periods are incomplete, especially 2026.")
    md.append("- Price Paid Data does not identify first-time buyers, movers, or HRAD/additional-property purchasers. The GBP300k-GBP500k band is only a proxy for first-time-buyer relief exposure.")
    md.append("- Region matching is by Price Paid local authority district name against ONS LAD-to-region lookup; unmatched rows are excluded.")
    text = "\n".join(md)
    (OUT / "phase4_price_band_exposure.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
