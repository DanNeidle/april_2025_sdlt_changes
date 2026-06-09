## Phase 5B Interim Results: Panel Exposure Test

Updated: 2026-05-26.

Coverage: HM Land Registry Price Paid Data for England, Jan 2024-Dec 2025. Exposure is measured as each local authority district's Jan 2024-Mar 2025 share of transactions above GBP300k. This is still a cautious descriptive panel test, not a final causal estimate.

Panel: 294 districts, 7,056 district-month observations.

### Aggregate Exposure Groups

| Group | Comparison | Earlier transactions | Later transactions | Change | % change |
| --- | --- | ---: | ---: | ---: | ---: |
| High exposure LADs, top third by pre-change share over GBP300k | Q1 2025 vs Q1 2024 | 50,538 | 83,274 | 32,736 | 64.8% |
| High exposure LADs, top third by pre-change share over GBP300k | Apr-Dec 2025 vs Apr-Dec 2024 | 194,821 | 140,842 | -53,979 | -27.7% |
| Middle exposure LADs | Q1 2025 vs Q1 2024 | 62,289 | 95,144 | 32,855 | 52.7% |
| Middle exposure LADs | Apr-Dec 2025 vs Apr-Dec 2024 | 240,633 | 183,589 | -57,044 | -23.7% |
| Low exposure LADs, bottom third by pre-change share over GBP300k | Q1 2025 vs Q1 2024 | 68,673 | 97,273 | 28,600 | 41.6% |
| Low exposure LADs, bottom third by pre-change share over GBP300k | Apr-Dec 2025 vs Apr-Dec 2024 | 259,297 | 203,651 | -55,646 | -21.5% |

### Fixed-Effects Panel Models

Model specification: monthly log transaction count is regressed on area fixed effects, calendar-month fixed effects, a Jan-Mar 2025 forestalling-period indicator, an Apr-Dec 2025 post-change indicator, and interactions between those period indicators and exposure.

| Specification | Post-change exposure coefficient | Approx. % effect | p-value | Forestalling exposure coefficient | Approx. % effect | p-value |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| High-exposure indicator, top third vs others | -0.073 | -7.1% | 0.000 | 0.077 | 8.0% | 0.000 |
| Continuous share over GBP300k, 0-to-1 scale | -0.167 | -15.4% | 0.000 | 0.155 | 16.8% | 0.000 |

Findings:

- In simple aggregates, high-exposure districts had a larger Q1 2025 forestalling surge and a larger Apr-Dec 2025 fall than low-exposure districts.
- In the fixed-effects indicator model, high-exposure districts had an additional post-change fall of about -7.1% relative to other districts, after area and calendar-month fixed effects. The p-value is 0.000.
- The continuous exposure model points in the same direction: moving from 0% to 100% pre-change share above GBP300k is associated with a -15.4% differential post-change effect. This scale is wider than realistic district-to-district differences, so it should be interpreted directionally.
- These results support the descriptive claim that higher-price areas saw a larger relative post-April 2025 fall in Price Paid transactions, but they do not by themselves identify SDLT as the sole cause.

Caveats:

- Price Paid Data is registration-based. Late registrations can still affect 2025, especially late 2025.
- Exposure is proxied by price bands only. Price Paid Data does not identify first-time buyers, HRAD/additional-property buyers, cash buyers, or chain status.
- The model controls for area and calendar-month fixed effects but does not yet include local labour-market conditions, local house-price changes, mortgage availability, or region-specific trends.