## Phase 8 Interim Results: SDLT Yield Calculation

Updated: 2026-05-26.

Coverage: HM Land Registry Price Paid Data for England, Apr-Dec 2024 and Apr-Dec 2025, matched to ONS English regions/local authorities. This is a transaction-price simulation, not HMRC administrative SDLT liability data.

Rate inputs:

- GOV.UK current residential SDLT rates: standard nil-rate band is GBP125k; first-time buyers pay 0% up to GBP300k and 5% from GBP300k to GBP500k if the price is not over GBP500k; additional-property purchases usually pay 5 percentage points on top.
- GOV.UK temporary-threshold measure: from 23 September 2022 to 31 March 2025, the standard nil-rate band was GBP250k; first-time-buyer nil-rate threshold was GBP425k and the FTB relief cap was GBP625k.

### Examples

| Price | Standard old | Standard new | Change | FTB old | FTB new | Change | HRAD old | HRAD new | Change |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GBP250,000 | GBP0 | GBP2,500 | GBP2,500 | GBP0 | GBP0 | GBP0 | GBP12,500 | GBP15,000 | GBP2,500 |
| GBP295,000 | GBP2,250 | GBP4,750 | GBP2,500 | GBP0 | GBP0 | GBP0 | GBP17,000 | GBP19,500 | GBP2,500 |
| GBP300,000 | GBP2,500 | GBP5,000 | GBP2,500 | GBP0 | GBP0 | GBP0 | GBP17,500 | GBP20,000 | GBP2,500 |
| GBP425,000 | GBP8,750 | GBP11,250 | GBP2,500 | GBP0 | GBP6,250 | GBP6,250 | GBP30,000 | GBP32,500 | GBP2,500 |
| GBP500,000 | GBP12,500 | GBP15,000 | GBP2,500 | GBP3,750 | GBP10,000 | GBP6,250 | GBP37,500 | GBP40,000 | GBP2,500 |
| GBP625,000 | GBP18,750 | GBP21,250 | GBP2,500 | GBP10,000 | GBP21,250 | GBP11,250 | GBP50,000 | GBP52,500 | GBP2,500 |
| GBP750,000 | GBP25,000 | GBP27,500 | GBP2,500 | GBP25,000 | GBP27,500 | GBP2,500 | GBP62,500 | GBP65,000 | GBP2,500 |

### Observed Apr-Dec 2025 Transactions

| Scenario | Transactions | Old-threshold simulated tax GBPm | New-threshold simulated tax GBPm | Mechanical gain GBPm | Gain per transaction |
| --- | ---: | ---: | ---: | ---: | ---: |
| standard_owner_occupier | 528,082 | 5,851.8 | 6,830.9 | 979.1 | GBP1,854 |
| first_time_buyer_if_eligible | 528,082 | 4,541.2 | 5,634.3 | 1,093.1 | GBP2,070 |
| additional_property_hrad | 528,082 | 15,892.4 | 16,871.5 | 979.1 | GBP1,854 |

### Behavioural Offset

This asks how much transaction loss would be needed to offset the mechanical yield gain on observed Apr-Dec 2025 transactions. The lost-transaction revenue is valued at the simulated old-threshold tax per transaction, because the counterfactual is no April 2025 threshold reversal.

| Scenario | Observed Apr-Dec transaction drop vs 2024 | Mechanical gain GBPm | Lost revenue if all observed drop was policy-caused GBPm | Break-even share of observed drop | Panel-implied high-exposure lost tx | Revenue loss from those tx GBPm | Net after panel-implied loss GBPm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| standard_owner_occupier | 166,669 | 979.1 | 1,846.9 | 53.0% | 10,666 | 284.4 | 694.7 |
| first_time_buyer_if_eligible | 166,669 | 1,093.1 | 1,433.2 | 76.3% | 10,666 | 242.1 | 851.0 |
| additional_property_hrad | 166,669 | 979.1 | 5,015.8 | 19.5% | 10,666 | 617.0 | 362.1 |

Findings:

- Under the standard-owner scenario, applying the post-April 2025 thresholds to observed Apr-Dec 2025 English Price Paid transactions mechanically raises simulated SDLT by GBP979.1m relative to the old temporary thresholds.
- If every Apr-Dec 2025 transaction were treated as first-time-buyer eligible where possible, the mechanical gain is larger, GBP1,093.1m, because the FTB nil-rate band and eligibility cap fell sharply.
- Under HRAD, the mechanical gain is GBP979.1m, essentially the same as the standard scenario because the 5 percentage-point surcharge is unchanged between old and new threshold structures.
- The observed Apr-Dec transaction drop from 2024 to 2025 is 166,669. Under the standard-owner scenario, the threshold change would only be revenue-negative in this simple framework if more than 53.0% of that entire observed drop were caused by the policy.
- Using the earlier panel estimate for high-exposure districts implies around 10,666 deterred high-exposure transactions. Valued at old-threshold standard SDLT, that is about GBP284.4m of lost receipts, leaving a positive net of about GBP694.7m against the mechanical gain.

Caveats:

- This is not HMRC administrative tax data. It excludes Northern Ireland, does not capture lease rent, linked transactions, reliefs other than stylised FTB relief, companies, non-resident surcharge, mixed-use transactions, or actual HRAD status.
- The first-time-buyer scenario is an upper-bound style sensitivity: Price Paid Data does not identify first-time buyers, so it treats every transaction as FTB where price-eligible.
- The behavioural offset uses the earlier high-exposure panel estimate as a rough transaction-loss input. It is not a full structural behavioural model.
- Recent Price Paid registrations can be incomplete, particularly late 2025.