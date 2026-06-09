# April 2025 Transaction Impact Projection

This applies OBR/HMRC transaction semi-elasticities to the fitted cohort model.

It is a theory-only projection. It does not use observed post-April 2025 transaction falls.

## Fitted Cohort Parameters Used

- Price-tilt beta: 0.657
- FTB local-share multiplier: 0.826
- Price Paid `O` property-type weight: 0.000

## Method

- Use 2024 Price Paid transactions as the same-month baseline composition.
- Apply fitted standard/FTB/HRAD cohort probabilities to each transaction.
- Calculate old temporary-threshold SDLT and post-April 2025 SDLT for each cohort.
- Convert the tax increase into a percentage-point effective tax-rate rise.
- Apply the OBR year-1 transaction semi-elasticity at that price.
- Aggregate the predicted transaction drag by baseline month.
- Apply each monthly drag to HMRC England and Northern Ireland residential transactions for the same month of 2024.

Average Apr-Dec modelled transaction drag: -2.75%.

## Monthly Drags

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