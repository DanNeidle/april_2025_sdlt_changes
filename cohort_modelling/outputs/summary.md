# Cohort Model First Pass

This is a cohort-construction model, not a transaction-response forecast.

## Method

- Price Paid transactions are the English residential transaction universe.
- Price Paid `O` property-type rows are excluded; the model uses detached, semi-detached, terraced, and flat/maisonette rows.
- Local first-time-buyer intensity is taken from ONS table 1e for 2024: first-time-buyer mortgage sales per 100 residential sales.
- Within each district-year, FTB probability is tilted towards lower-price transactions using UK HPI regional first-time-buyer and former-owner average prices.
- HRAD/additional-property shares are calibrated by quarter to HMRC HRAD residential receipts where the discontinued quarterly SDLT tables provide targets.
- No SDLT-change transaction response is applied.

## Recent Quarterly Fit

| Quarter | Price Paid transactions | Weighted FTB | Weighted HRAD | Model residential receipts | HMRC residential receipts | Gap | Model FTBR claims | HMRC FTBR claims |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2024 Q1 | 170,259 | 71,155 | 32,948 | GBP1,822.2m | GBP1,740.0m | 4.7% | 24,064 | 25,100 |
| 2024 Q2 | 194,721 | 79,145 | 42,566 | GBP2,119.9m | GBP2,170.0m | -2.3% | 28,236 | 31,400 |
| 2024 Q3 | 223,711 | 89,901 | 43,560 | GBP2,519.8m | GBP2,600.0m | -3.1% | 33,437 | 37,800 |
| 2024 Q4 | 238,132 | 96,374 | 48,187 | GBP2,852.0m | GBP3,015.0m | -5.4% | 35,677 | 41,700 |
| 2025 Q1 | 263,495 | 105,121 | 36,579 | GBP2,887.1m | GBP2,595.0m | 11.3% | 42,890 | 46,100 |

## Caveats

- Price Paid does not identify buyer type; all buyer-type fields are fractional estimates.
- ONS local FTB shares are mortgage-sales shares, so cash first-time buyers are not directly observed.
- HMRC receipts are rounded and include Northern Ireland; Price Paid here is England only.
- Completion-date Price Paid data and HMRC return/receipt timing will not align perfectly.