# Copyright (c) 2026 Tax Policy Associates Ltd.
# Licensed under the MIT licence.
# SPDX-License-Identifier: MIT

from __future__ import annotations

import json
from pathlib import Path


OUT = Path("code/outputs")


def money_m(value: float) -> float:
    return value / 1_000_000


def fmt_m(value: float) -> str:
    return f"{money_m(value):,.1f}"


def fmt(value: float) -> str:
    return f"{value:,.0f}"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    prevented_transactions = [
        {
            "estimate": "Narrow panel differential, high-exposure LADs only",
            "transactions": 10_666,
            "basis": "Phase 8 behavioural-offset calculation using the Phase 5B high-exposure panel coefficient.",
            "interpretation": "Most defensible narrow estimate; captures additional high-exposure loss relative to other districts, not all SDLT effects.",
        },
        {
            "estimate": "Ex ante standard-buyer elasticity, England Apr-Dec 2025",
            "transactions": 17_500,
            "basis": "Approximate: observed Apr-Dec 2025 English Price Paid transactions grossed up by the Part 1 standard-buyer average predicted transaction drag of 3.2%.",
            "interpretation": "Useful order-of-magnitude estimate for the national standard-threshold effect.",
        },
        {
            "estimate": "Net observed 2025 fall after acceleration",
            "transactions": 72_478,
            "basis": "Matched English Price Paid count: the Apr-Dec 2025 fall vs Apr-Dec 2024, net of the Q1 2025 forestalling surge vs Q1 2024.",
            "interpretation": "Better upper bound than the gross Apr-Dec fall, but still not credible as an SDLT-only estimate because it includes market conditions and registration effects.",
        },
    ]

    spending_per_prevented_move = [5_000, 10_000, 20_000]
    gva_share_of_spending = [0.4, 0.6]
    gva_per_job_year = 75_000

    impact_rows = []
    for estimate in prevented_transactions[:2]:
        tx = estimate["transactions"]
        for spend in spending_per_prevented_move:
            gross_spending = tx * spend
            for gva_share in gva_share_of_spending:
                gva = gross_spending * gva_share
                impact_rows.append(
                    {
                        "estimate": estimate["estimate"],
                        "prevented_transactions": tx,
                        "spending_per_prevented_move": spend,
                        "gross_moving_related_spending_m": money_m(gross_spending),
                        "gva_share": gva_share,
                        "illustrative_gva_m": money_m(gva),
                        "illustrative_job_years_at_75k_gva": gva / gva_per_job_year,
                    }
                )

    results = {
        "prevented_transactions": prevented_transactions,
        "observed_netting": {
            "q1_2025_acceleration_vs_q1_2024": 94_191,
            "apr_dec_2025_fall_vs_apr_dec_2024": 166_669,
            "net_observed_2025_fall_after_acceleration": 72_478,
            "calculation": "166,669 Apr-Dec fall minus 94,191 Q1 acceleration = 72,478 net observed fall.",
        },
        "impact_assumptions": {
            "spending_per_prevented_move": spending_per_prevented_move,
            "gva_share_of_spending": gva_share_of_spending,
            "gva_per_job_year": gva_per_job_year,
            "warning": "These are illustrative gross effects. Some spending would be displaced to other consumption, and some transactions would be delayed rather than permanently prevented.",
        },
        "impact_rows": impact_rows,
        "qualitative_channels": [
            "housing-market liquidity",
            "estate agency, conveyancing, surveying, removals, mortgage broking, and home-improvement activity",
            "housing misallocation: families unable to upsize and older households deterred from downsizing",
            "first-time buyer affordability in London and the South East",
            "landlord/investor participation and rental supply",
            "wellbeing and housing satisfaction for households with a sustained desire or need to move",
        ],
    }
    (OUT / "phase9_wider_impact.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    md: list[str] = []
    md.append("## Part 4 Interim Results: Wider Impact")
    md.append("")
    md.append("Updated: 2026-05-26.")
    md.append("")
    md.append("This section estimates orders of magnitude. The transaction estimates are not HMRC administrative estimates, and the GDP/job figures are illustrative gross effects rather than a full macroeconomic model.")
    md.append("")
    md.append("### How many transactions were prevented?")
    md.append("")
    md.append("| Estimate | Prevented transactions | Basis | Interpretation |")
    md.append("| --- | ---: | --- | --- |")
    for row in prevented_transactions:
        md.append(f"| {row['estimate']} | {fmt(row['transactions'])} | {row['basis']} | {row['interpretation']} |")
    md.append("")
    md.append("Working conclusion:")
    md.append("")
    md.append("- A defensible public-data estimate is in the low tens of thousands, not hundreds of thousands.")
    md.append("- The narrowest panel-based estimate is about 10,700 prevented or displaced Apr-Dec 2025 transactions in high-exposure English districts.")
    md.append("- An ex ante standard-buyer elasticity estimate gives about 17,500 prevented or displaced Apr-Dec 2025 English transactions.")
    md.append("- The gross Apr-Dec fall is about 166,700 transactions, but it should not be used as the observed comparator because many transactions were accelerated before the deadline.")
    md.append("- Netting the 94,200 Q1 2025 acceleration against the Apr-Dec fall leaves about 72,500 fewer matched English Price Paid transactions in 2025 than in 2024. This is still an upper bound only, not an SDLT-only estimate.")
    md.append("")
    md.append("### Illustrative GDP and jobs impact")
    md.append("")
    md.append("Assumptions: each prevented move loses GBP5k, GBP10k, or GBP20k of gross moving-related spending; 40% to 60% of that spending is treated as domestic GVA; one job-year is roughly GBP75k of GVA. These are sensitivity assumptions, not sourced point estimates.")
    md.append("")
    md.append("| Prevented-transaction estimate | Transactions | Spending per move | Gross spending GBPm | GVA share | Illustrative GVA GBPm | Job-years at GBP75k GVA |")
    md.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for row in impact_rows:
        md.append(
            f"| {row['estimate']} | {fmt(row['prevented_transactions'])} | GBP{fmt(row['spending_per_prevented_move'])} | {row['gross_moving_related_spending_m']:,.1f} | {row['gva_share']:.0%} | {row['illustrative_gva_m']:,.1f} | {fmt(row['illustrative_job_years_at_75k_gva'])} |"
        )
    md.append("")
    md.append("Interpretation:")
    md.append("")
    md.append("- On the narrow panel estimate, gross moving-related spending at risk is roughly GBP53m to GBP213m, implying about GBP21m to GBP128m of illustrative GVA, or around 300 to 1,700 job-years.")
    md.append("- On the ex ante standard-buyer estimate, gross moving-related spending at risk is roughly GBP88m to GBP350m, implying about GBP35m to GBP210m of illustrative GVA, or around 500 to 2,800 job-years.")
    md.append("- These are not net GDP estimates. Some spending would be displaced elsewhere in the economy, and some transactions may be delayed rather than permanently lost.")
    md.append("")
    md.append("### Wider channels")
    md.append("")
    md.append("- Mobility and allocation: the strongest wider effect is likely not short-run GDP, but housing misallocation. The Mirrlees Review/IFS view is that transactions taxes discourage mutually beneficial moves and stop property being held by those who value it most.")
    md.append("- Labour market: the Hilber and Lyytikäinen study found SDLT had a strong negative effect on housing-related and short-distance moves, but did not find an adverse effect on job-induced or long-distance mobility. That suggests the main distortion is housing allocation rather than measured labour mobility.")
    md.append("- Housing fit: English Housing Survey evidence shows substantial mismatch in the stock: around 40% of English households are under-occupied, while around 3% are overcrowded. SDLT can make mutually beneficial downsizing/upsizing chains harder.")
    md.append("- Wellbeing: the evidence supports a qualitative channel rather than a cash number. Blocking moves can reduce housing satisfaction for households with a sustained desire or need to relocate; studies using UK household panel data find moving can improve housing satisfaction for those who wanted to move. But happiness effects are heterogeneous and not safely monetisable here.")
    md.append("- Distribution: the burden is geographically uneven. The transaction effect appears concentrated in higher-price areas, especially where first-time buyers are near the relief boundary.")
    text = "\n".join(md)
    (OUT / "phase9_wider_impact.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
