# Fitted Cohort Model

This fits the cohort model parameters to minimise equal-weight percentage-error RMSE against HMRC residential receipts and HMRC FTBR claims for 2024 Q1 to 2025 Q1.

The fit changes only cohort-allocation parameters. It still does not apply any transaction-response prediction from the April 2025 SDLT change.

## Best Parameters

- Price-tilt beta: 0.657
- FTB local-share multiplier: 0.826
- Price Paid `O` property-type weight: 0.000
- Combined objective score: 5.09%
- Residential receipts RMSE: 5.98%
- Residential receipts mean absolute error: 5.39%
- FTBR claims RMSE diagnostic: 4.01%

## Five-Quarter Fit

| Quarter | Model residential receipts | HMRC residential receipts | Gap | Weighted FTB | Weighted HRAD | Model FTBR claims | HMRC FTBR claims |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2024 Q1 | GBP1,809.7m | GBP1,740.0m | 4.0% | 65,132 | 36,411 | 26,416 | 25,100 |
| 2024 Q2 | GBP2,104.8m | GBP2,170.0m | -3.0% | 73,478 | 46,741 | 31,270 | 31,400 |
| 2024 Q3 | GBP2,502.6m | GBP2,600.0m | -3.7% | 83,758 | 47,849 | 36,736 | 37,800 |
| 2024 Q4 | GBP2,834.3m | GBP3,015.0m | -6.0% | 89,550 | 52,751 | 39,296 | 41,700 |
| 2025 Q1 | GBP2,862.1m | GBP2,595.0m | 10.3% | 99,166 | 39,886 | 47,204 | 46,100 |

## Interpretation

- This is an in-sample fit. It should not be treated as validation.
- FTBR claims are included in the objective because they are the best direct observed constraint on the FTB cohort.
- HRAD shares remain calibrated to HMRC HRAD receipts where available.
- A simulated annealing approach is possible, but this three-parameter objective is low-dimensional enough for SciPy differential evolution followed by local Powell polishing.