Copyright (c) 2026 Tax Policy Associates Ltd. Licensed under the MIT licence.

# Cohort Modelling

This folder contains the buyer-type cohort model used as a sensitivity check in
the article. The headline chart uses the simpler 3.2% standard-buyer price-mix
estimate. This model asks whether adding an inferred standard/first-time-buyer/
HRAD mix materially changes that national result.

It is a much more complex approach, and the assumptions are rather questionable. 
Ultimately, it did not produce significantly different responses, and therefore the
analysis in the article proceeds using the simpler approach. 

Price Paid Data does not identify buyer type. That's the major limitation. 
The model therefore assigns each transaction fractional probabilities:

- `standard_probability`
- `ftb_probability`
- `hrad_probability`

Those probabilities are inferred from ONS local first-time-buyer shares, UK HPI
regional buyer-type price profiles, HMRC FTBR claims, HMRC residential receipts
and HMRC HRAD targets. The result is a fitted modelling allocation, not a
transaction-by-transaction truth.

After fitting, we then checked against the previous year and found a *better* fit, 
so it doesn't appear to be overfit to the initial data. 

## Scripts

- `cohort_model.py`: builds an initial standard/FTB/HRAD allocation and writes
  summary outputs.
- `fit_cohort_model.py`: fits the cohort-allocation parameters against HMRC
  residential receipts and FTBR claims for 2024 Q1 to 2025 Q1.
- `model_transaction_impact.py`: applies OBR/HMRC year-1 transaction
  semi-elasticities to the fitted cohorts and estimates the April-December 2025
  transaction drag.

The archived 2023 validation pass is in `code/archive/cohort_modelling/`.

## Active Inputs

- `code/data/price_paid/pp-2024.csv`
- `code/data/price_paid/pp-2025.csv`
- `code/data/ons_housing/ONS_first_time_buyer_mortgage_sales_by_local_authority_2006_2024.xlsx`
- `code/data/hpi/First-Time-Buyer-Former-Owner-Occupied-2026-03.csv`
- `code/data/hmrc/SDLT_Tab_Q1_2025_quarterly_discontinued.ods`
- `code/data/hmrc/MPT_Tab_Apr_26_monthly_property_transactions.ods`
- `code/data/lookups/LAD24_to_RGN24_EN.csv`

## Fitted Parameters

From `outputs/fit_results.json`:

| Parameter | Value |
| --- | ---: |
| `price_tilt_beta` | 0.657 |
| `ftb_share_multiplier` | 0.826 |
| `other_property_weight` | 0.000 |

The exact `other_property_weight` is effectively zero, supporting exclusion of
Price Paid `O` rows for this purpose.

## Article Result

`model_transaction_impact.py` gives an average April-December 2025 modelled
transaction drag of `-2.75%`, rounded in the article to about `2.8%`.

Monthly drags:

| Projection month | Predicted transaction drag |
| --- | ---: |
| 2025-04 | -2.66% |
| 2025-05 | -2.72% |
| 2025-06 | -2.77% |
| 2025-07 | -2.74% |
| 2025-08 | -2.77% |
| 2025-09 | -2.77% |
| 2025-10 | -2.74% |
| 2025-11 | -2.78% |
| 2025-12 | -2.79% |

## Outputs

- `outputs/fit_summary.md`
- `outputs/fit_results.json`
- `outputs/fitted_quarterly_revenue_fit.csv`
- `outputs/transaction_impact_summary.md`
- `outputs/transaction_impact_monthly_drags.csv`
