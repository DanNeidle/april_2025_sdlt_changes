# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import csv
import json
import math
import re
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[2]
CODE = ROOT / "code"
SCRIPTS = CODE / "scripts"
DATA = CODE / "data"
OUT = Path(__file__).resolve().parent / "outputs"

sys.path.insert(0, str(SCRIPTS))
from phase1_reproduce_numbers import ods_sheet_rows, parse_number  # noqa: E402
from phase4_price_band_exposure import load_region_lookup, norm_name  # noqa: E402


PRICE_FILES = [
    DATA / "price_paid" / "pp-2024.csv",
    DATA / "price_paid" / "pp-2025.csv",
]
PRICE_PAID_DWELLING_TYPES = {"D", "S", "T", "F"}

ONS_FTB_LOCAL_AUTHORITY = DATA / "ons_housing" / "ONS_first_time_buyer_mortgage_sales_by_local_authority_2006_2024.xlsx"
HPI_BUYER_PRICES = DATA / "hpi" / "First-Time-Buyer-Former-Owner-Occupied-2026-03.csv"
HMRC_QUARTERLY_SDLT = DATA / "hmrc" / "SDLT_Tab_Q1_2025_quarterly_discontinued.ods"

FTB_SHARE_YEAR = 2024
PRICE_TILT_BETA = 1.8
MIN_FTB_PROB = 0.005
MAX_FTB_PROB = 0.90
DEFAULT_HRAD_SHARE_OF_NON_FTB = 0.18

HPI_REGION_ALIASES = {
    "West Midlands": "West Midlands Region",
}


@dataclass(frozen=True)
class ModelAssumptions:
    ftb_share_year: int
    price_tilt_beta: float
    min_ftb_probability: float
    max_ftb_probability: float
    default_hrad_share_of_non_ftb: float
    hrad_calibration: str
    caveat: str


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


def standard_bands(completion_date: datetime) -> list[tuple[int | None, float]]:
    if completion_date < datetime(2025, 4, 1):
        return [(250_000, 0.00), (925_000, 0.05), (1_500_000, 0.10), (None, 0.12)]
    return [(125_000, 0.00), (250_000, 0.02), (925_000, 0.05), (1_500_000, 0.10), (None, 0.12)]


def hrad_surcharge(completion_date: datetime) -> float:
    return 0.05 if completion_date >= datetime(2024, 10, 31) else 0.03


def standard_sdlt(price: int, completion_date: datetime) -> float:
    return sliced_tax(price, standard_bands(completion_date))


def ftb_sdlt(price: int, completion_date: datetime) -> float:
    if completion_date < datetime(2025, 4, 1):
        if price <= 625_000:
            return sliced_tax(price, [(425_000, 0.00), (625_000, 0.05)])
    elif price <= 500_000:
        return sliced_tax(price, [(300_000, 0.00), (500_000, 0.05)])
    return standard_sdlt(price, completion_date)


def hrad_sdlt(price: int, completion_date: datetime) -> float:
    return standard_sdlt(price, completion_date) + price * hrad_surcharge(completion_date)


def quarter_for(dt: datetime) -> str:
    return f"{dt.year} Q{((dt.month - 1) // 3) + 1}"


def month_for(dt: datetime) -> str:
    return dt.strftime("%Y-%m")


def parse_quarter_label(value: str) -> str | None:
    match = re.match(r"^(20\d{2}) Q([1-4])", value.strip())
    if not match:
        return None
    return f"{match.group(1)} Q{match.group(2)}"


def fmt_money_m(value: float | None) -> str:
    if value is None or math.isnan(value):
        return ""
    return f"{value / 1_000_000:,.1f}"


def safe_div(numerator: float, denominator: float) -> float | None:
    if denominator == 0 or math.isnan(denominator):
        return None
    return numerator / denominator


def clipped(value: float | None, lower: float, upper: float) -> float | None:
    if value is None or math.isnan(value):
        return None
    return max(lower, min(value, upper))


def load_ftb_share_by_district(year: int = FTB_SHARE_YEAR) -> dict[str, float]:
    wb = load_workbook(ONS_FTB_LOCAL_AUTHORITY, read_only=True, data_only=True)
    ws = wb["1e"]
    header: list[Any] | None = None
    out: dict[str, float] = {}
    for row in ws.iter_rows(values_only=True):
        if row and row[0] == "Local authority code":
            header = list(row)
            continue
        if not header or not row or not row[0]:
            continue
        item = dict(zip(header, row))
        name = item.get("Local authority name")
        raw_share = item.get(year)
        if not name or raw_share in (None, ":"):
            continue
        try:
            out[norm_name(str(name))] = max(0.0, min(float(raw_share) / 100, 0.95))
        except (TypeError, ValueError):
            continue
    if not out:
        raise ValueError("No ONS local-authority FTB shares loaded")
    return out


def load_hpi_buyer_prices() -> dict[tuple[str, str], tuple[float, float]]:
    out: dict[tuple[str, str], tuple[float, float]] = {}
    with HPI_BUYER_PRICES.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            try:
                ftb = float(row["First_Time_Buyer_Average_Price"])
                former = float(row["Former_Owner_Occupier_Average_Price"])
            except (TypeError, ValueError):
                continue
            if ftb > 0 and former > 0:
                out[(row["Region_Name"], row["Date"][:7])] = (ftb, former)
    return out


def load_hmrc_quarterly_targets() -> dict[str, dict[str, float]]:
    def table_rows(sheet: str, header_name: str) -> list[dict[str, object]]:
        rows = ods_sheet_rows(HMRC_QUARTERLY_SDLT, sheet)
        header_idx = next(i for i, row in enumerate(rows) if row and row[0] == header_name)
        headers = rows[header_idx]
        out_rows = []
        for raw in rows[header_idx + 1 :]:
            q = parse_quarter_label(raw[0] if raw else "")
            if not q:
                continue
            row = {"quarter": q}
            for idx, header in enumerate(headers[1:], start=1):
                if header and idx < len(raw):
                    row[header] = raw[idx]
            out_rows.append(row)
        return out_rows

    by_q: dict[str, dict[str, float]] = defaultdict(dict)
    for row in table_rows("Table_1b", "Year/ Quarter"):
        q = str(row["quarter"])
        by_q[q]["hmrc_residential_receipts"] = (parse_number(row.get("Net residential receipts")) or 0) * 1_000_000
        by_q[q]["hmrc_residential_transactions"] = parse_number(row.get("Residential transactions")) or 0
    for row in table_rows("Table_3b", "Year/ Quarter"):
        q = str(row["quarter"])
        by_q[q]["hmrc_hrad_receipts"] = (parse_number(row.get("HRAD receipts")) or 0) * 1_000_000
        pct = str(row.get("Percentage of residential receipts") or "").replace("%", "")
        by_q[q]["hmrc_hrad_pct_residential_receipts"] = (parse_number(pct) or 0) / 100
    for row in table_rows("Table_4", "Year/ Quarter"):
        q = str(row["quarter"])
        by_q[q]["hmrc_ftbr_claims"] = parse_number(row.get("Number of FTBR claims")) or 0
        by_q[q]["hmrc_ftbr_amount_relieved"] = (parse_number(row.get("Estimated amount relieved")) or 0) * 1_000_000
        pct = str(row.get("FTBR transactions as a percentage of residential transactions") or "").replace("%", "")
        by_q[q]["hmrc_ftbr_pct_residential_transactions"] = (parse_number(pct) or 0) / 100
    return dict(by_q)


def transaction_rows(
    *,
    include_other_property_type: bool = False,
    price_files: list[Path] | None = None,
) -> list[dict[str, Any]]:
    lookup = load_region_lookup()
    rows: list[dict[str, Any]] = []
    for path in price_files or PRICE_FILES:
        with path.open(newline="", encoding="utf-8") as f:
            for row in csv.reader(f):
                try:
                    price = int(row[1])
                    dt = datetime.strptime(row[2][:10], "%Y-%m-%d")
                except (ValueError, IndexError):
                    continue
                property_type = row[4] if len(row) > 4 else ""
                if property_type not in PRICE_PAID_DWELLING_TYPES and not (include_other_property_type and property_type == "O"):
                    continue
                district_raw = row[12] if len(row) > 12 else ""
                district = norm_name(district_raw)
                region = lookup.get(district)
                if not region:
                    continue
                standard_tax = standard_sdlt(price, dt)
                ftb_tax = ftb_sdlt(price, dt)
                hrad_tax = hrad_sdlt(price, dt)
                rows.append(
                    {
                        "price": price,
                        "date": dt,
                        "month": month_for(dt),
                        "quarter": quarter_for(dt),
                        "year": dt.year,
                        "district": district,
                        "district_raw": district_raw,
                        "property_type": property_type,
                        "region": region,
                        "standard_tax": standard_tax,
                        "ftb_tax": ftb_tax,
                        "hrad_tax": hrad_tax,
                    }
                )
    return rows


def add_ftb_probabilities(
    rows: list[dict[str, Any]],
    *,
    price_tilt_beta: float = PRICE_TILT_BETA,
    ftb_share_multiplier: float = 1.0,
    ftb_share_year: int = FTB_SHARE_YEAR,
    min_ftb_probability: float = MIN_FTB_PROB,
    max_ftb_probability: float = MAX_FTB_PROB,
) -> None:
    ftb_shares = load_ftb_share_by_district(ftb_share_year)
    hpi_prices = load_hpi_buyer_prices()
    national_default = sum(ftb_shares.values()) / len(ftb_shares)

    region_values: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        share = ftb_shares.get(row["district"])
        if share is not None:
            region_values[row["region"]].append(share)
    region_defaults = {
        region: sum(values) / len(values)
        for region, values in region_values.items()
        if values
    }

    tilt_by_group: dict[tuple[str, int], list[float]] = defaultdict(list)
    for row in rows:
        raw_share = ftb_shares.get(row["district"], region_defaults.get(row["region"], national_default))
        row["target_ftb_share"] = max(0.0, min(raw_share * ftb_share_multiplier, 0.95))
        hpi_region = HPI_REGION_ALIASES.get(row["region"], row["region"])
        ftb_avg, former_avg = hpi_prices.get((hpi_region, row["month"])) or hpi_prices.get(("England", row["month"])) or (250_000, 300_000)
        row["hpi_ftb_average_price"] = ftb_avg
        row["hpi_former_owner_average_price"] = former_avg
        tilt = (ftb_avg / max(row["price"], 40_000)) ** price_tilt_beta
        row["ftb_price_tilt"] = max(0.20, min(tilt, 4.00))
        tilt_by_group[(row["district"], row["year"])].append(row["ftb_price_tilt"])

    mean_tilt = {
        key: sum(values) / len(values)
        for key, values in tilt_by_group.items()
    }
    for row in rows:
        mean = mean_tilt[(row["district"], row["year"])]
        prob = row["target_ftb_share"] * row["ftb_price_tilt"] / mean
        row["ftb_probability"] = max(min_ftb_probability, min(prob, max_ftb_probability))
        row["ftbr_benefit"] = row["standard_tax"] - row["ftb_tax"]
        row["ftbr_claim_probability"] = row["ftb_probability"] if row["ftbr_benefit"] > 0 else 0.0
        row["base_tax_without_hrad"] = (
            row["ftb_probability"] * row["ftb_tax"]
            + (1 - row["ftb_probability"]) * row["standard_tax"]
        )
        row["hrad_full_tax_pool"] = (1 - row["ftb_probability"]) * row["hrad_tax"]
        row["hrad_incremental_pool"] = (1 - row["ftb_probability"]) * (row["hrad_tax"] - row["standard_tax"])


def empty_quarter() -> dict[str, float]:
    return {
        "price_paid_transactions": 0,
        "price_paid_value": 0.0,
        "ftb_weighted_transactions": 0.0,
        "ftbr_weighted_claims": 0.0,
        "base_tax_without_hrad": 0.0,
        "hrad_full_tax_pool": 0.0,
        "hrad_incremental_pool": 0.0,
    }


def quarterly_calibration(rows: list[dict[str, Any]], hmrc: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    by_q: dict[str, dict[str, float]] = defaultdict(empty_quarter)
    for row in rows:
        weight = float(row.get("population_weight", 1.0))
        agg = by_q[row["quarter"]]
        agg["price_paid_transactions"] += weight
        agg["price_paid_value"] += row["price"] * weight
        agg["ftb_weighted_transactions"] += row["ftb_probability"] * weight
        agg["ftbr_weighted_claims"] += row["ftbr_claim_probability"] * weight
        agg["base_tax_without_hrad"] += row["base_tax_without_hrad"] * weight
        agg["hrad_full_tax_pool"] += row["hrad_full_tax_pool"] * weight
        agg["hrad_incremental_pool"] += row["hrad_incremental_pool"] * weight

    out: list[dict[str, Any]] = []
    hrad_calibrated: list[float] = []
    for quarter in sorted(by_q):
        item: dict[str, Any] = {"quarter": quarter, **by_q[quarter], **hmrc.get(quarter, {})}
        item["hrad_share_needed_for_hrad_receipts"] = clipped(
            safe_div(item.get("hmrc_hrad_receipts", math.nan), item["hrad_full_tax_pool"]),
            0,
            0.95,
        )
        item["hrad_share_needed_for_total_residential_receipts"] = clipped(
            safe_div(
                item.get("hmrc_residential_receipts", math.nan) - item["base_tax_without_hrad"],
                item["hrad_incremental_pool"],
            ),
            0,
            0.95,
        )
        if item["hrad_share_needed_for_hrad_receipts"] is not None:
            hrad_calibrated.append(item["hrad_share_needed_for_hrad_receipts"])
        out.append(item)

    fallback = sum(hrad_calibrated[-4:]) / len(hrad_calibrated[-4:]) if hrad_calibrated else DEFAULT_HRAD_SHARE_OF_NON_FTB
    for item in out:
        hrad_share = item["hrad_share_needed_for_hrad_receipts"]
        item["hrad_share_of_non_ftb_used"] = hrad_share if hrad_share is not None else fallback
        item["model_residential_receipts"] = item["base_tax_without_hrad"] + item["hrad_share_of_non_ftb_used"] * item["hrad_incremental_pool"]
        item["model_hrad_receipts"] = item["hrad_share_of_non_ftb_used"] * item["hrad_full_tax_pool"]
        non_ftb = item["price_paid_transactions"] - item["ftb_weighted_transactions"]
        item["hrad_weighted_transactions"] = item["hrad_share_of_non_ftb_used"] * non_ftb
        item["standard_weighted_transactions"] = non_ftb - item["hrad_weighted_transactions"]
        target = item.get("hmrc_residential_receipts")
        item["residential_receipts_gap"] = item["model_residential_receipts"] - target if target else None
        item["residential_receipts_gap_pct"] = safe_div(item["residential_receipts_gap"], target) * 100 if target else None
        claims = item.get("hmrc_ftbr_claims")
        item["ftbr_claims_gap"] = item["ftbr_weighted_claims"] - claims if claims else None
        item["ftbr_claims_gap_pct"] = safe_div(item["ftbr_claims_gap"], claims) * 100 if claims else None
    return out


def empty_month() -> dict[str, float]:
    return {
        "transactions": 0,
        "value": 0.0,
        "standard_weighted_transactions": 0.0,
        "ftb_weighted_transactions": 0.0,
        "hrad_weighted_transactions": 0.0,
        "ftbr_weighted_claims": 0.0,
        "model_residential_receipts": 0.0,
        "ftb_probability_sum": 0.0,
        "hrad_probability_sum": 0.0,
    }


def monthly_cohorts(rows: list[dict[str, Any]], calibration: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    hrad_by_quarter = {
        row["quarter"]: row["hrad_share_of_non_ftb_used"]
        for row in calibration
    }
    by_region: dict[tuple[str, str, str], dict[str, float]] = defaultdict(empty_month)
    england: dict[tuple[str, str], dict[str, float]] = defaultdict(empty_month)

    for row in rows:
        weight = float(row.get("population_weight", 1.0))
        hrad_share = hrad_by_quarter.get(row["quarter"], DEFAULT_HRAD_SHARE_OF_NON_FTB)
        hrad_probability = (1 - row["ftb_probability"]) * hrad_share
        standard_probability = 1 - row["ftb_probability"] - hrad_probability
        model_tax = (
            row["ftb_probability"] * row["ftb_tax"]
            + standard_probability * row["standard_tax"]
            + hrad_probability * row["hrad_tax"]
        )
        for key in ((row["month"], row["quarter"], row["region"]), (row["month"], row["quarter"], "England")):
            target = by_region[key] if len(key) == 3 and key[2] != "England" else england[(row["month"], row["quarter"])]
            target["transactions"] += weight
            target["value"] += row["price"] * weight
            target["standard_weighted_transactions"] += standard_probability * weight
            target["ftb_weighted_transactions"] += row["ftb_probability"] * weight
            target["hrad_weighted_transactions"] += hrad_probability * weight
            target["ftbr_weighted_claims"] += row["ftbr_claim_probability"] * weight
            target["model_residential_receipts"] += model_tax * weight
            target["ftb_probability_sum"] += row["ftb_probability"] * weight
            target["hrad_probability_sum"] += hrad_probability * weight

    regional_rows = []
    for (month, quarter, region), vals in sorted(by_region.items()):
        row = {"month": month, "quarter": quarter, "region": region, **vals}
        row["mean_ftb_probability"] = vals["ftb_probability_sum"] / vals["transactions"]
        row["mean_hrad_probability"] = vals["hrad_probability_sum"] / vals["transactions"]
        regional_rows.append(row)

    england_rows = []
    for (month, quarter), vals in sorted(england.items()):
        row = {"month": month, "quarter": quarter, **vals}
        row["mean_ftb_probability"] = vals["ftb_probability_sum"] / vals["transactions"]
        row["mean_hrad_probability"] = vals["hrad_probability_sum"] / vals["transactions"]
        england_rows.append(row)
    return regional_rows, england_rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_outputs(rows: list[dict[str, Any]], calibration: list[dict[str, Any]], regional: list[dict[str, Any]], england: list[dict[str, Any]]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUT / "quarterly_revenue_fit.csv", calibration)
    write_csv(OUT / "monthly_cohorts_by_region.csv", regional)
    write_csv(OUT / "monthly_cohorts_england.csv", england)

    calibrated_values = [
        row["hrad_share_needed_for_hrad_receipts"]
        for row in calibration
        if row.get("hrad_share_needed_for_hrad_receipts") is not None
    ]
    latest_hrad = sum(calibrated_values[-4:]) / len(calibrated_values[-4:]) if calibrated_values else DEFAULT_HRAD_SHARE_OF_NON_FTB
    summary = {
        "assumptions": asdict(
            ModelAssumptions(
                ftb_share_year=FTB_SHARE_YEAR,
                price_tilt_beta=PRICE_TILT_BETA,
                min_ftb_probability=MIN_FTB_PROB,
                max_ftb_probability=MAX_FTB_PROB,
                default_hrad_share_of_non_ftb=DEFAULT_HRAD_SHARE_OF_NON_FTB,
                hrad_calibration="Quarterly share of non-FTB transactions is calibrated to HMRC HRAD receipts where quarterly data exists; later quarters use the latest four-quarter mean.",
                caveat="Price Paid is English residential completions/registrations; HMRC targets are SDLT residential return data for England and Northern Ireland and are rounded/provisional.",
            )
        ),
        "rows": {
            "transactions": len(rows),
            "quarters": len(calibration),
            "months": len(england),
        },
        "latest_calibrated_hrad_share_of_non_ftb": latest_hrad,
        "outputs": [
            "quarterly_revenue_fit.csv",
            "monthly_cohorts_by_region.csv",
            "monthly_cohorts_england.csv",
            "summary.json",
            "summary.md",
        ],
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    recent_quarters = {"2024 Q1", "2024 Q2", "2024 Q3", "2024 Q4", "2025 Q1"}
    recent = [row for row in calibration if row["quarter"] in recent_quarters and row.get("hmrc_residential_receipts")]

    lines = [
        "# Cohort Model First Pass",
        "",
        "This is a cohort-construction model, not a transaction-response forecast.",
        "",
        "## Method",
        "",
        "- Price Paid transactions are the English residential transaction universe.",
        "- Price Paid `O` property-type rows are excluded; the model uses detached, semi-detached, terraced, and flat/maisonette rows.",
        f"- Local first-time-buyer intensity is taken from ONS table 1e for {FTB_SHARE_YEAR}: first-time-buyer mortgage sales per 100 residential sales.",
        "- Within each district-year, FTB probability is tilted towards lower-price transactions using UK HPI regional first-time-buyer and former-owner average prices.",
        "- HRAD/additional-property shares are calibrated by quarter to HMRC HRAD residential receipts where the discontinued quarterly SDLT tables provide targets.",
        "- No SDLT-change transaction response is applied.",
        "",
        "## Recent Quarterly Fit",
        "",
        "| Quarter | Price Paid transactions | Weighted FTB | Weighted HRAD | Model residential receipts | HMRC residential receipts | Gap | Model FTBR claims | HMRC FTBR claims |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in recent:
        gap = row.get("residential_receipts_gap_pct")
        lines.append(
            f"| {row['quarter']} | {row['price_paid_transactions']:,.0f} | "
            f"{row['ftb_weighted_transactions']:,.0f} | {row['hrad_weighted_transactions']:,.0f} | "
            f"GBP{fmt_money_m(row['model_residential_receipts'])}m | "
            f"GBP{fmt_money_m(row['hmrc_residential_receipts'])}m | "
            f"{gap:.1f}% | "
            f"{row['ftbr_weighted_claims']:,.0f} | {row['hmrc_ftbr_claims']:,.0f} |"
        )
    lines.extend(
        [
            "",
            "## Caveats",
            "",
            "- Price Paid does not identify buyer type; all buyer-type fields are fractional estimates.",
            "- ONS local FTB shares are mortgage-sales shares, so cash first-time buyers are not directly observed.",
            "- HMRC receipts are rounded and include Northern Ireland; Price Paid here is England only.",
            "- Completion-date Price Paid data and HMRC return/receipt timing will not align perfectly.",
        ]
    )
    (OUT / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    rows = transaction_rows()
    add_ftb_probabilities(rows)
    hmrc = load_hmrc_quarterly_targets()
    calibration = quarterly_calibration(rows, hmrc)
    regional, england = monthly_cohorts(rows, calibration)
    write_outputs(rows, calibration, regional, england)
    print((OUT / "summary.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
