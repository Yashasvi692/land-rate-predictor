# Phase 3 historical bid benchmark

**Verdict.** Reported high bids support a reproducible research experiment in Kokapet and Raidurg. The available data block accepted-price and award-probability models. Yapral remains in evidence mode for both current resale rates and the 12-month trend.

## Reproduce the results

Run `python -B benchmark.py` for the table below or use `python -B benchmark.py --format json` for each fold’s predictions, error, signed bias, training release, held-out parcels and data fingerprint. Add `--database resale.sqlite3` to audit the current local resale snapshot. The default run uses the checked-in Yapral seed. [Benchmark dataset](../data/auction-benchmark.json) · [Original evidence audit](./FREE_DATA_AUDIT.md)

Evidence cutoff 2026-12-13. Monetary units are INR crore per acre.

| Held-out release | Lots | Median bid | Reserve MdAPE | Prior local median MdAPE | Local reserve ratio MdAPE | Kokapet ratio transfer MdAPE |
|---|---:|---:|---:|---:|---:|---:|
| Kokapet August 2023 | 7 | 73.000 | 52.1% | 46.3% | 24.8% | — |
| Raidurg October 2025 | 2 | 159.250 | 35.8% | — | — | 33.9% |
| Kokapet November–December 2025 | 6 | 136.875 | 27.7% | 46.7% | 50.9% | — |
| Raidurg May–June 2026 | 2 | 220.500 | 36.6% | 27.4% | 7.5% | 12.4% |
| Raidurg August 2026 | 2 | 266.500 | 34.3% | 17.3% | 4.2% | 9.2% |

Yapral has 4 candidate histories across 3 of 35 reviewed quarters. The latest candidate is 2022-05-12.

## How the auction tests were run

Each fold holds out a whole auction release. Training uses the latest usable release with results reported before the first held-out session. It removes any parcel repeated in the held-out release. The results are reported high bids calculated from historical reporting and reconstructed plot matches. Some matches were assembled later. This limits the exercise to retrospective research and does not establish a frozen, prospective backtest.

The reserve is the price published for the offered lot. The prior local median uses the median reported high bid from the previous eligible local release. The local reserve ratio multiplies the new reserve by the ratio of the previous local median high bid to its reserve. The transfer uses the same ratio from the previous eligible Kokapet release to estimate each Raidurg high bid. Each plotted offer has equal weight. MdAPE is the median absolute percentage error, with the reported high bid in the denominator.

The original Kokapet audit scores reproduce to one decimal place. The local ratio reduced error to 24.8% in 2023. In 2025 it overshot the bids and returned 50.9% error, compared with 27.7% for the reserve alone. Across the two Raidurg releases where both ratio methods were available, the local ratio had lower error than the Kokapet transfer. Each of the three Raidurg releases had two lots. That sample limits any conclusion about another issuer, date, plot scale or area.

**Sample boundaries.** Kokapet contributes 21 identified attempts on 19 parcels. Nineteen prices enter the benchmark, with 13 held out and six used for the first historical comparison. The 2021 unnumbered plot and adjacent Golden Mile are outside the original matched cohort. The three November–December 2025 auction dates are one release. Kokapet Plot 9 has weaker lot-level sourcing and is retained for parity with the audit. Raidurg contributes six large development-site lots across three releases. Its smaller November 2025 lots fall outside the tested cohort. A bundled May 2026 offer counts as one lot. [Kokapet crosswalk](https://sadat.in/intelligence/hyderabad/neopolis-kokapet-plot-by-plot/) · [Kokapet 2025 issuer brochure](https://www.hmda.gov.in/wp-content/uploads/2020/07/HMDA_Neopolis_Phase-III.pdf) · [Smaller Raidurg offers](https://timesofindia.indiatimes.com/city/hyderabad/raidurg-auction-adds-another-rs-160-crore-to-telanganas-coffers/amp_articleshow/125232909.cms) · [Raidurg large-lot May–June results](https://www.newindianexpress.com/amp/story/states/telangana/2026/Jun/02/telangana-nets-rs-1038-crore-from-raidurg-land-e-auction)

## What qualified as an award outcome

| Cohort | Registered | First payment reported | Cancelled after a bid | No bids reported | Award verification unavailable |
|---|---:|---:|---:|---:|---:|
| Kokapet | 1 | 0 | 1 | 1 | 18 |
| Raidurg | 0 | 1 | 0 | 0 | 5 |

Kokapet Plot 8 has an HMDA letter and a registered sale deed. Raidurg P1 has a reported 25% first-stage payment. Kokapet Plot 17 received a lone bid in September 2026 and the auction was later reported cancelled. The same plot received no bids in November. Both attempts stay in the evidence ledger and are outside the benchmark sample. There are too few confirmed award prices and too many unknown outcomes to estimate award probability or train on accepted prices. [Plot 8 deed and allotment](https://bhvl.in/wp-content/uploads/2025/07/20-sale-deed.pdf#page=23) · [Raidurg payment reporting](https://www.newindianexpress.com/amp/story/states/telangana/2026/Aug/29/raidurg-plot-fetches-rs-269-cr-per-acre-in-hyderabad) · [Plot 17 issuer schedule](https://www.hmda.gov.in/wp-content/uploads/2020/07/Auction-November-2026MSTC-Event-IDs.pdf#page=2) · [Plot 17 outcomes](https://www.newindianexpress.com/cities/hyderabad/2026/Nov/28/no-takers-for-hmda-plots-at-neopolis-moosapet)

## Yapral resale feasibility

The active local snapshot and checked-in seed produce the same evidence verdict. The three observed quarters are 2020 Q1, 2021 Q4 and 2022 Q2. None has a matching observed quarter one year later. The four candidates lack confirmed vacancy in the review, and permission to reuse bulk registry data for training remains unverified. I could verify document lookups, a public stamp-duty reference and government registration statistics. A free, reusable quarterly extract of comparable vacant-plot resale consideration in Yapral remains unconfirmed. [Yapral review and draft data enquiry](./YAPRAL_RESALE_PILOT.md) · [Registration & Stamps](https://www.telangana.gov.in/departments/revenue-registration-and-stamps/) · [Bhu Bharati lookup](https://bhubharati.telangana.gov.in/viewMarketValueLandStampDuty?lang=en) · [Government registration statistics](https://www.telangana.gov.in/wp-content/uploads/2023/12/Telangana-State-at-a-Glance-2023.pdf#page=31)

| Target | Phase 3 decision and release dependency |
|---|---|
| Reported high bid | Historical research only. Record predictions before the next eligible auction and score against the announced reserve and prior local baseline. Complete later releases and more varied lots are needed to judge stability and uncertainty. |
| Accepted price and award probability | Collect full release outcomes with explicit awards, rejected bids, no bids, defaults and later payments where recorded. Estimate probability against a complete denominator and accepted price against verified awards. |
| Current registered resale rate | Obtain reusable recent land-only deeds or comparable quarterly aggregates, then verify class, vacancy and date coverage. |
| 12-month resale trend | Collect enough comparable quarters for at least two independent historical 12-month evaluations before fitting a model. Test against a no-change forecast. |

Phase 3 tools and reports stay in the research workflow. The market-facing release thresholds remain defined in the [development specification](./DEVELOPMENT_SPEC.md).
