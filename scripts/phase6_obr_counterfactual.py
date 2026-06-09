# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook

from phase1_reproduce_numbers import DATA, OUT, extract_hmrc_receipts, month_key
from phase1_reproduce_numbers import find_table, ods_sheet_rows, parse_number


FORECAST_FILES = {
    "OBR October 2024 EFO": DATA / "obr" / "comparator_forecasts" / "obr_october_2024_detailed_forecast_tables_receipts.xlsx",
    "OBR March 2025 EFO": DATA / "obr" / "comparator_forecasts" / "obr_march_2025_detailed_forecast_tables_receipts.xlsx",
    "OBR November 2025 EFO": DATA / "obr" / "comparator_forecasts" / "obr_november_2025_detailed_forecast_tables_receipts.xlsx",
    "OBR March 2026 EFO": DATA / "obr" / "detailed_forecast_tables" / "efo-march-2026-detailed-forecast-tables-receipts.xlsx",
}

ROWS = [
    "Total SDLT",
    "SDLT from residential property",
    "SDLT from non-residential property",
    "Total property transaction taxes",
]


def extract_obr_table(path: Path) -> dict[str, dict[str, float]]:
    wb = load_workbook(path, data_only=True, read_only=True)
    ws = wb["3.7"]
    header_row = None
    years: dict[int, str] = {}
    for row in ws.iter_rows(values_only=True):
        vals = list(row)
        if "2025-26" in vals:
            header_row = vals
            for i, value in enumerate(vals):
                if isinstance(value, str) and value[:4].isdigit():
                    years[i] = value
            break
    if not years:
        raise ValueError(f"Could not find forecast years in {path}")
    out: dict[str, dict[str, float]] = {}
    wanted = set(ROWS)
    for row in ws.iter_rows(values_only=True):
        vals = list(row)
        label = vals[1] if len(vals) > 1 else None
        if label in wanted:
            out[label] = {}
            for i, year in years.items():
                value = vals[i] if i < len(vals) else None
                if isinstance(value, (int, float)):
                    out[label][year] = float(value)
    return out


def financial_year_sdlt(series: dict[str, float], start_year: int) -> float:
    months = [
        (start_year, "April"),
        (start_year, "May"),
        (start_year, "June"),
        (start_year, "July"),
        (start_year, "August"),
        (start_year, "September"),
        (start_year, "October"),
        (start_year, "November"),
        (start_year, "December"),
        (start_year + 1, "January"),
        (start_year + 1, "February"),
        (start_year + 1, "March"),
    ]
    return sum(series[month_key(year, month)] for year, month in months)


def all_hmrc_sdlt_monthly() -> dict[str, float]:
    path = DATA / "hmrc" / "NS_Table_hmrc_tax_receipts_nics_apr_2026.ods"
    rows = ods_sheet_rows(path, "Receipts_Monthly")
    headers, data_rows = find_table(rows, "Table 1 HMRC Receipts by month")
    idx = headers.index("Stamp Duty Land Tax")
    out: dict[str, float] = {}
    for row in data_rows:
        if row and len(row) > idx:
            value = parse_number(row[idx])
            if value is not None:
                out[row[0]] = value
    return out


def fmt(value: float) -> str:
    return f"{value:,.3f}"


def fmt1(value: float) -> str:
    return f"{value:,.1f}"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    forecasts = {name: extract_obr_table(path) for name, path in FORECAST_FILES.items()}
    sdlt = all_hmrc_sdlt_monthly()
    actual_fy_2025_26 = financial_year_sdlt(sdlt, 2025) / 1_000
    actual_fy_2024_25 = financial_year_sdlt(sdlt, 2024) / 1_000

    comparison_rows = []
    for name, table in forecasts.items():
        forecast = table["Total SDLT"].get("2025-26")
        if forecast is None:
            continue
        comparison_rows.append(
            {
                "forecast": name,
                "total_sdlt_2025_26_forecast": forecast,
                "actual_hmrc_cash_sdlt_2025_26": actual_fy_2025_26,
                "actual_minus_forecast": actual_fy_2025_26 - forecast,
                "actual_pct_forecast": actual_fy_2025_26 / forecast * 100,
            }
        )

    results = {
        "actual_hmrc_cash_sdlt": {
            "2024-25": actual_fy_2024_25,
            "2025-26": actual_fy_2025_26,
        },
        "forecasts": forecasts,
        "comparison_rows": comparison_rows,
    }
    (OUT / "phase6_obr_counterfactual.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    md: list[str] = []
    md.append("## Phase 6 Interim Results: OBR Forecast Comparator")
    md.append("")
    md.append("Updated: 2026-05-26.")
    md.append("")
    md.append("This compares HMRC cash-basis SDLT receipts for financial year 2025-26 with OBR `Total SDLT` forecasts in successive EFO detailed receipts tables. It is a forecast-comparator check, not a full no-change counterfactual.")
    md.append("")
    md.append(f"HMRC cash-basis SDLT actual: GBP{fmt(actual_fy_2024_25)}bn in 2024-25 and GBP{fmt(actual_fy_2025_26)}bn in 2025-26.")
    md.append("")
    md.append("| Forecast vintage | OBR Total SDLT forecast for 2025-26 GBPbn | HMRC cash SDLT actual 2025-26 GBPbn | Actual minus forecast GBPbn | Actual as % of forecast |")
    md.append("| --- | ---: | ---: | ---: | ---: |")
    for row in comparison_rows:
        md.append(
            f"| {row['forecast']} | {fmt(row['total_sdlt_2025_26_forecast'])} | {fmt(row['actual_hmrc_cash_sdlt_2025_26'])} | {fmt(row['actual_minus_forecast'])} | {fmt1(row['actual_pct_forecast'])}% |"
        )
    md.append("")
    md.append("Relevant OBR sector forecasts:")
    md.append("")
    md.append("| Forecast vintage | Residential SDLT 2025-26 GBPbn | Non-residential SDLT 2025-26 GBPbn | Total property transaction taxes 2025-26 GBPbn |")
    md.append("| --- | ---: | ---: | ---: |")
    for name, table in forecasts.items():
        residential = table.get("SDLT from residential property", {}).get("2025-26")
        nonres = table.get("SDLT from non-residential property", {}).get("2025-26")
        total_ptt = table.get("Total property transaction taxes", {}).get("2025-26")
        md.append(f"| {name} | {fmt(residential)} | {fmt(nonres)} | {fmt(total_ptt)} |")
    md.append("")
    md.append("Findings:")
    md.append("")
    md.append("- Actual HMRC cash SDLT receipts for 2025-26 were GBP15.159bn, above the October 2024, March 2025, and November 2025 OBR `Total SDLT` forecasts for 2025-26, but slightly below the March 2026 forecast.")
    md.append("- This weakens a simple annual `backfired` story: on the annual HMRC cash SDLT measure, 2025-26 receipts were not below the pre- or around-policy OBR forecasts.")
    md.append("- This does not settle the no-change counterfactual. OBR forecasts include policy, macro, housing-market, and outturn updates; the March 2025 forecast was already close to the April 2025 threshold change and may not represent a clean no-change baseline.")
    md.append("")
    md.append("Caveats:")
    md.append("")
    md.append("- HMRC actuals here are cash receipts. OBR table 3.7 says property transaction taxes are in GBP billions; some OBR tables are accrued or sectoral depending on line. This is a useful comparator, not a perfect accounting reconciliation.")
    md.append("- This is annual FY 2025-26, not the Telegraph's Jan-Apr 2026 window.")
    text = "\n".join(md)
    (OUT / "phase6_obr_counterfactual.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
