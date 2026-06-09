# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import csv
import json
import re
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from odf.opendocument import load
from odf.table import Table, TableCell, TableRow
from odf.text import P


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "code" / "data"
OUT = ROOT / "code" / "outputs"


MONTHS = ["January", "February", "March", "April"]


def cell_text(cell: TableCell) -> str:
    parts: list[str] = []
    for p in cell.getElementsByType(P):
        for node in p.childNodes:
            if node.nodeType == node.TEXT_NODE:
                parts.append(str(node.data))
    if parts:
        return "".join(parts).strip()
    for attr in ("value", "datevalue"):
        value = cell.getAttribute(attr)
        if value is not None:
            return str(value).strip()
    return ""


def iter_row_values(row: TableRow, max_cols: int = 200) -> list[str]:
    values: list[str] = []
    for cell in row.getElementsByType(TableCell):
        repeat = int(cell.getAttribute("numbercolumnsrepeated") or "1")
        text = cell_text(cell)
        for _ in range(repeat):
            values.append(text)
            if len(values) >= max_cols:
                return values
    while values and values[-1] == "":
        values.pop()
    return values


def ods_sheet_rows(path: Path, sheet_name: str) -> list[list[str]]:
    doc = load(str(path))
    for table in doc.spreadsheet.getElementsByType(Table):
        if table.getAttribute("name") == sheet_name:
            return [iter_row_values(row) for row in table.getElementsByType(TableRow)]
    raise ValueError(f"Sheet not found: {sheet_name} in {path}")


def parse_number(value: str) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text == "[X]":
        return None
    text = text.replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def format_millions(value: float) -> str:
    return f"{value:,.0f}"


def percent_change(new: float, old: float) -> float:
    return (new - old) / old * 100


def read_ons_mm9f() -> dict[str, float]:
    path = DATA / "ons_public_finances" / "ONS_MM9F_stamp_duty_land_property.csv"
    rows: list[list[str]] = []
    with path.open(newline="", encoding="utf-8-sig") as f:
        sample = f.read(2048)
        f.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t")
        reader = csv.reader(f, dialect)
        rows = [row for row in reader if row]
    out: dict[str, float] = {}
    for row in rows:
        if len(row) >= 2 and re.match(r"^20\d{2} [A-Z]{3}$", row[0].strip()):
            n = parse_number(row[1])
            if n is not None:
                out[row[0].strip()] = n
    return out


def month_key(year: int, month: str, ons: bool = False) -> str:
    return f"{year} {month[:3].upper()}" if ons else f"{month} {year}"


def find_table(rows: list[list[str]], first_header: str) -> tuple[list[str], list[list[str]]]:
    for i, row in enumerate(rows):
        if row and row[0] == first_header:
            return row, rows[i + 1 :]
    raise ValueError(f"Header not found: {first_header}")


def row_map(rows: Iterable[list[str]], key_col: int = 0) -> dict[str, list[str]]:
    mapped: dict[str, list[str]] = {}
    for row in rows:
        if len(row) > key_col and row[key_col]:
            mapped[row[key_col]] = row
    return mapped


def extract_hmrc_receipts() -> dict[str, dict[str, float]]:
    path = DATA / "hmrc" / "NS_Table_hmrc_tax_receipts_nics_apr_2026.ods"
    rows = ods_sheet_rows(path, "Receipts_Monthly")
    headers, data_rows = find_table(rows, "Table 1 HMRC Receipts by month")
    wanted = [i for i, h in enumerate(headers) if "Stamp" in h or h in {"Table 1 HMRC Receipts by month"}]
    data = row_map(data_rows)
    result: dict[str, dict[str, float]] = OrderedDict()
    for idx in wanted:
        if idx == 0:
            continue
        series = headers[idx]
        result[series] = {}
        for year in (2025, 2026):
            for month in MONTHS:
                row = data.get(month_key(year, month))
                if row and idx < len(row):
                    val = parse_number(row[idx])
                    if val is not None:
                        result[series][month_key(year, month)] = val
    return result


def extract_mpt() -> dict[str, object]:
    path = DATA / "hmrc" / "MPT_Tab_Apr_26_monthly_property_transactions.ods"
    q_rows = ods_sheet_rows(path, "Residential_quarterly")
    q_headers, q_data = find_table(q_rows, "Calendar Quarter")
    q = row_map(q_data)
    q_result = {}
    for key in ("2025 Quarter 1", "2026 Quarter 1"):
        row_key = next(k for k in q if k == key or k.startswith(f"{key} "))
        row = q[row_key]
        q_result[key] = {q_headers[i]: parse_number(row[i]) for i in range(1, min(len(q_headers), len(row)))}

    m_rows = ods_sheet_rows(path, "Residential_monthly")
    m_headers, m_data = find_table(m_rows, "Month and year")
    m = row_map(m_data)
    m_result = {}
    for year in (2024, 2025, 2026):
        for month in ("January", "February", "March", "April"):
            key = f"{month} {year}"
            if key in m:
                row = m[key]
                m_result[key] = {m_headers[i]: parse_number(row[i]) for i in range(1, min(len(m_headers), len(row)))}
    return {"quarterly": q_result, "monthly": m_result}


def sum_months(series: dict[str, float], year: int) -> float:
    return sum(series[month_key(year, month, ons=True)] for month in MONTHS)


def make_markdown(results: dict[str, object]) -> str:
    ons = results["ons_mm9f"]
    hmrc = results["hmrc_receipts"]
    mpt = results["mpt"]

    lines: list[str] = []
    lines.append("## Phase 1 Results: Basic Number Reproduction")
    lines.append("")
    lines.append("Updated: 2026-05-26.")
    lines.append("")
    lines.append("### Receipts")
    lines.append("")
    lines.append("| Source / series | Jan-Apr 2025 | Jan-Apr 2026 | Change | % change |")
    lines.append("| --- | ---: | ---: | ---: | ---: |")
    for row in results["receipt_summary_rows"]:
        lines.append(
            f"| {row['series']} | {row['jan_apr_2025']} | {row['jan_apr_2026']} | {row['change']} | {row['pct_change']} |"
        )
    lines.append("")
    lines.append("Key points:")
    lines.append("")
    lines.append("- The ONS MM9F land/property stamp duty series gives Jan-Apr 2026 receipts of GBP4.843bn, down GBP223m or 4.4% from Jan-Apr 2025.")
    lines.append("- The HMRC cash receipts workbook contains a series labelled `Stamp Duty Land Tax`, giving Jan-Apr 2026 receipts of GBP4.338bn, down GBP275m or 6.0% from Jan-Apr 2025. This closely reproduces the Telegraph's `GBP4.3bn` and `around 6%` figures.")
    lines.append("- The difference appears to be definitional: ONS MM9F is a wider land/property stamp duty series, while the article appears to use HMRC's SDLT cash receipts series.")
    lines.append("")
    lines.append("### Transactions")
    lines.append("")
    lines.append("| Series | Q1 2025 | Q1 2026 | Change | % change |")
    lines.append("| --- | ---: | ---: | ---: | ---: |")
    for row in results["transaction_summary_rows"]:
        lines.append(
            f"| {row['series']} | {row['q1_2025']} | {row['q1_2026']} | {row['change']} | {row['pct_change']} |"
        )
    lines.append("")
    lines.append("Key points:")
    lines.append("")
    lines.append("- HMRC's non-seasonally adjusted UK residential quarterly series gives Q1 2026 transactions of 269,120, down 70,500 or 20.8% from Q1 2025. This reproduces the article's rounded 269,000 vs 340,000 comparison.")
    lines.append("- The seasonally adjusted UK residential quarterly series gives Q1 2026 transactions of 304,130, down 76,430 or 20.1% from Q1 2025. The article appears to use the non-seasonally adjusted UK total.")
    lines.append("- HMRC's commentary says the March 2026 seasonally adjusted residential figure was 104,070 and 41% lower than March 2025, but that this large year-on-year fall was driven by elevated March 2025 transactions ahead of April 2025 SDLT threshold changes.")
    lines.append("- HMRC also says the statistics are completions, on average two to four months after an initial offer, so they do not necessarily represent current market strength.")
    return "\n".join(lines)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    ons_series = read_ons_mm9f()
    ons_2025 = sum_months(ons_series, 2025)
    ons_2026 = sum_months(ons_series, 2026)

    hmrc_receipts = extract_hmrc_receipts()
    mpt = extract_mpt()

    receipt_rows = [
        {
            "series": "ONS MM9F land/property stamp duty",
            "jan_apr_2025": format_millions(ons_2025),
            "jan_apr_2026": format_millions(ons_2026),
            "change": format_millions(ons_2026 - ons_2025),
            "pct_change": f"{percent_change(ons_2026, ons_2025):.1f}%",
        }
    ]
    for series, values in hmrc_receipts.items():
        if all(month_key(year, month) in values for year in (2025, 2026) for month in MONTHS):
            v2025 = sum(values[month_key(2025, month)] for month in MONTHS)
            v2026 = sum(values[month_key(2026, month)] for month in MONTHS)
            receipt_rows.append(
                {
                    "series": f"HMRC cash receipts: {series}",
                    "jan_apr_2025": format_millions(v2025),
                    "jan_apr_2026": format_millions(v2026),
                    "change": format_millions(v2026 - v2025),
                    "pct_change": f"{percent_change(v2026, v2025):.1f}%",
                }
            )

    q = mpt["quarterly"]
    transaction_rows = []
    for series in ("UK", "UK (seasonally adjusted)", "England", "Scotland", "Wales", "Northern Ireland"):
        v2025 = q["2025 Quarter 1"][series]
        v2026 = q["2026 Quarter 1"][series]
        transaction_rows.append(
            {
                "series": f"HMRC residential transactions: {series}",
                "q1_2025": format_millions(v2025),
                "q1_2026": format_millions(v2026),
                "change": format_millions(v2026 - v2025),
                "pct_change": f"{percent_change(v2026, v2025):.1f}%",
            }
        )

    results = {
        "ons_mm9f": ons_series,
        "hmrc_receipts": hmrc_receipts,
        "mpt": mpt,
        "receipt_summary_rows": receipt_rows,
        "transaction_summary_rows": transaction_rows,
    }
    (OUT / "phase1_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (OUT / "phase1_results.md").write_text(make_markdown(results), encoding="utf-8")
    print(make_markdown(results))


if __name__ == "__main__":
    main()
