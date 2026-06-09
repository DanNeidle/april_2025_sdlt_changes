Copyright (c) 2026 Tax Policy Associates Ltd. Licensed under the MIT licence.

# SDLT Analysis Code

This folder contains the public analysis code for our June 2026 SDLT article on 
the April 2025 SDLT threshold change

Note you don't need this repo if you just want the data behind our charts on the
public website. Just click the download button on those charts.

The data files aren't in GitHub for size and copyright reasons.
To reproduce the analysis, first recreate `code/data/` using the file list below.

Unfortunately, we can't provide any support or guidance with using these materials.

## Folder Structure

- `data/`: active source data needed to reproduce the calculations. See `data/README.md`.
- `scripts/`: active analysis and chart-generation scripts.
- `outputs/`: active generated results and chart JSON.
- `outputs/wp_charts/`: chart JSON files (for Apache echarts) embedded in the WordPress.
- `cohort_modelling/`: fitted standard/first-time-buyer/HRAD cohort model used
  as a sensitivity check for the simple 3.2% transaction-drag estimate.

## Recreating `code/data/`

Create the folder structure:

```bash
mkdir -p code/data/{hmrc,hpi,lookups,macroeconomic,obr/comparator_forecasts,obr/detailed_forecast_tables,ons_housing,ons_public_finances,price_paid}
```

Then download or regenerate these active input files. Keep the filenames exactly
as shown, because the scripts refer to these paths directly.

### HMRC

- `code/data/hmrc/MPT_Tab_Apr_26_monthly_property_transactions.ods`
  - Source: HMRC monthly property transactions, April 2026 release.
- `code/data/hmrc/NS_Table_hmrc_tax_receipts_nics_apr_2026.ods`
  - Source: HMRC tax receipts and National Insurance contributions, April 2026
    release.
- `code/data/hmrc/SDLT_Tab_Q1_2025_quarterly_discontinued.ods`
  - Source: HMRC discontinued quarterly SDLT statistics, Q1 2025 release.
- `code/data/hmrc/Annual_Stamps_2024_25_correction.ods`
  - Source: HMRC annual stamp tax statistics, 2024-25 correction.
- `code/data/hmrc/uk_monthly_property_transactions_commentary_apr_2026.html`
  - Source: HMRC UK monthly property transactions commentary, April 2026.

### Price Paid And Location

- `code/data/price_paid/pp-2024.csv`
- `code/data/price_paid/pp-2025.csv`
  - Source: HM Land Registry Price Paid Data annual files.
- `code/data/lookups/LAD24_to_RGN24_EN.csv`
  - Source: ONS local-authority-to-region lookup for English LADs and regions.

### Buyer-Type Cohort Inputs

- `code/data/ons_housing/ONS_first_time_buyer_mortgage_sales_by_local_authority_2006_2024.xlsx`
  - Source: ONS first-time-buyer mortgage sales by local authority.
- `code/data/hpi/First-Time-Buyer-Former-Owner-Occupied-2026-03.csv`
  - Source: UK House Price Index March 2026 data downloads.

### OBR

- `code/data/obr/comparator_forecasts/obr_october_2024_detailed_forecast_tables_receipts.xlsx`
- `code/data/obr/comparator_forecasts/obr_march_2025_detailed_forecast_tables_receipts.xlsx`
- `code/data/obr/comparator_forecasts/obr_november_2025_detailed_forecast_tables_receipts.xlsx`
  - Source: OBR October 2024, March 2025 and November 2025 Economic and fiscal
    outlook detailed forecast tables.
- `code/data/obr/detailed_forecast_tables/efo-march-2026-detailed-forecast-tables-receipts.xlsx`
  - Source: OBR March 2026 Economic and fiscal outlook detailed forecast
    tables.

### ONS Public Finances

- `code/data/ons_public_finances/ONS_MM9F_stamp_duty_land_property.csv`
  - Source: ONS public sector finances time series MM9F.

### Macro Context

- `code/data/macroeconomic/BoE_IUDBEDR_official_bank_rate.csv`
- `code/data/macroeconomic/BoE_LPMVTVX_mortgage_approvals_house_purchase_sa.csv`
- `code/data/macroeconomic/BoE_quoted_mortgage_rates_selected.csv`
  - Source: Bank of England database.
- `code/data/macroeconomic/ONS_MGSX_unemployment_rate_16plus_sa.csv`
- `code/data/macroeconomic/ONS_average_weekly_earnings_time_series_EMP.csv`
  - Source: ONS time series downloads.

Once these files are in place, install the Python dependencies and run the
scripts below.

## Active Scripts

- `scripts/phase0_theory_elasticity.py`: applies OBR/HMRC transaction
  semi-elasticities to standard-buyer and first-time-buyer SDLT examples.
- `scripts/phase1_reproduce_numbers.py`: reproduces the Telegraph transaction and
  receipts comparisons and provides shared ODS/receipt helpers.
- `scripts/phase2_forestalling.py`: analyses the March 2025 forestalling spike and
  provides HMRC monthly receipt/transaction helpers for chart generation.
- `scripts/phase4_price_band_exposure.py`: builds English regional and local-authority
  price-band exposure measures from Price Paid Data.
- `scripts/phase5b_panel_exposure_test.py`: estimates the relative post-change
  high-exposure local-authority transaction effect.
- `scripts/phase5c_theory_vs_actual.py`: calculates the transaction-weighted 3.2%
  standard-buyer price-mix estimate and first-time-buyer sensitivity.
- `scripts/phase6_obr_counterfactual.py`: compares actual 2025-26 HMRC cash SDLT
  receipts with OBR total SDLT forecasts.
- `scripts/phase7_market_context.py`: summarises mortgage approvals, interest rates,
  unemployment and earnings context.
- `scripts/phase8_sdlt_yield_calculation.py`: simulates old/new SDLT liabilities over
  Price Paid transactions and estimates a behavioural revenue offset.
- `scripts/phase9_wider_impact.py`: builds prevented-transaction and illustrative wider
  impact estimates.
- `scripts/generate_sdlt_threshold_change_charts.py`: writes the two April 2025 SDLT
  threshold-impact charts.
- `scripts/generate_wordpress_article_assets.py`: writes the four theory/actual
  transaction and receipt projection charts.

## Reproducing The Main Outputs

Install dependencies from `requirements.txt`, then run scripts from the project
root in dependency order:

```bash
python code/scripts/phase0_theory_elasticity.py
python code/scripts/phase1_reproduce_numbers.py
python code/scripts/phase2_forestalling.py
python code/scripts/phase4_price_band_exposure.py
python code/scripts/phase5b_panel_exposure_test.py
python code/scripts/phase5c_theory_vs_actual.py
python code/scripts/phase6_obr_counterfactual.py
python code/scripts/phase7_market_context.py
python code/scripts/phase8_sdlt_yield_calculation.py
python code/scripts/phase9_wider_impact.py
python code/scripts/generate_sdlt_threshold_change_charts.py
python code/scripts/generate_wordpress_article_assets.py
```

For the cohort-model sensitivity:

```bash
python code/cohort_modelling/fit_cohort_model.py
python code/cohort_modelling/model_transaction_impact.py
```

## Active WordPress Chart Outputs

The live article embeds these local chart JSON assets:

- `outputs/wp_charts/sdlt-april-2025-tax-increase-pounds.json`
- `outputs/wp_charts/sdlt-april-2025-tax-increase-percent.json`
- `outputs/wp_charts/sdlt-theory-projection-transactions.json`
- `outputs/wp_charts/sdlt-theory-projection-receipts.json`
- `outputs/wp_charts/sdlt-theory-vs-actual-transactions.json`
- `outputs/wp_charts/sdlt-theory-vs-actual-receipts.json`

These were constructed to work with our custom Apache echarts plugin, but should be generally usable with echarts. 
