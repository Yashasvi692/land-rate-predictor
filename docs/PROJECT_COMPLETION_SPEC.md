# Parcel Atlas · Final delivery specification

**Project end — Friday, 5 February 2027 at 18:00 IST.** Phase 6 covers auction discovery, outcomes and the final resale experiment. Phase 7 covers testing, release and handoff. Development ends with a recorded release decision on that date. Missing records, unanswered requests, later auction results and future forecast horizons cannot extend the project.

This plan assumes one developer for eight working weeks starting 14 December 2026, a ₹0 data budget and the existing Python, SQLite and JavaScript application. It sets the remaining scope and dates for the [roadmap](./DEVELOPMENT_ROADMAP.md). The [development requirements](./DEVELOPMENT_SPEC.md) and [model release checks](./PHASE_4_SPEC.md) govern the features below.

## What the user gets

- **Research a plot.** Search or hover over a reviewed location, then pin its dated sales and sources. See separate decisions for the current registered rate and the 12-month resale change. Each unavailable estimate explains which evidence is missing. The coverage table lets the user compare locations.
- **Research an auction.** Filter public land offers by location, issuer, land use, tenure, deadline and budget. Open the official notice, latest terms, price basis and outcome history. Use the cash worksheet to test a bid against explicit costs and assumed exit proceeds.
- **Check the evidence.** Inspect which issuers, periods and lots were reviewed, how many outcomes were verified and where a model passed. The final release includes a reproducible snapshot, a dated coverage report and instructions for running and restoring the product.

**Primary success measure.** Record whether at least one locality has a validated, published 12-month resale range for a defined vacant residential plot. Report the wider Hyderabad coverage goal separately. An evidence-only release can pass software acceptance while the forecasting objective remains unmet.

## Milestones

All deadlines are at 18:00 IST. The maintainer owns implementation and handoff. The same developer can perform source review and model evaluation, recording the two decisions separately.

| Due | Milestone | Demonstration required |
|---|---|---|
| 18 Dec 2026 | 6.1 · Freeze the audit | Reproduce the three-area baseline. Check the HMDA control against the notice and lot schedules. Save the independent inventory, source windows, eligible cohorts, splits and model thresholds before scoring. |
| 23 Dec 2026 | 6.2 · Review both additional issuers | Trace one Housing Board and one TGIIC offer to the original notice where available. Demonstrate search, terms, latest status and source links. Record any issuer gap explicitly. |
| 30 Dec 2026 | 6.3 · Reconcile the calendar | Show per-issuer capture counts, missed and duplicate lots, amended IST deadlines, reoffers and an outcome timeline. Finish the secondary source review. |
| 8 Jan 2027 | 6.4 · Decide which experiments can run | Finish the free resale search in all three areas. Produce counts by size band and quarter, record reuse decisions and run the transfer checks. Freeze eligible inputs for evaluation. |
| 15 Jan 2027 | 6.5 · Close the evidence review | Check outcomes for the last time for model scoring. Save input hashes, scores on held-out data or failed criteria, and a decision for each target. Freeze the analysis. Later corrections can update listings or withdraw an estimate. |
| 22 Jan 2027 | 7.1 · Freeze features | Demonstrate the map, coverage report, calendar, worksheet, missing data and release withdrawal together. Start a release candidate. Only fixes, verification and handoff remain. |
| 29 Jan 2027 | 7.2 · Decide deployment | Run the acceptance suite and recovery drill. Record measured latency, data freshness, hosting readiness and the chosen delivery route. |
| **5 Feb 2027** | **7.3 · End the project** | Recheck active listings, rerun acceptance on the exact delivery revision, deliver the release or failure report, and close the project. |

## Phase 6 · Scope and acceptance

### Auction inventory

Use the Hyderabad Metropolitan Region for discovery. Include residential, commercial, agricultural, industrial and mixed-use land. Keep unclear use visible as unclassified. Identify leases, partial interests, improved properties and bundles explicitly. Count a bundle sold for one price as one offer.

1. **Control.** The Phase 5 catalog starts with 116 attempts. For HMDA notification 654 dated 21 November 2026, reconcile exactly 110 unique attempts across Mokila (61), Shabad (35), Turkayamjal (11), Khanamet (2) and Kistareddypet (1). Compare identifiers and extents to the individual schedules. A duplicate and a missing lot can cancel out in a total. [Frozen catalog](https://github.com/Yashasvi692/land-rate-predictor/blob/f9372f455ebdcdb099289d711aa9fdd263dc1971/data/auctions.json) · [Official notice](https://www.hmda.gov.in/wp-content/uploads/2020/07/HMDA-e-Auction-Notification_December-2026-%E2%80%93-English.pdf#page=1) · [HMDA schedules](https://www.hmda.gov.in/auctions/)
2. **Main audit.** Review land notices first published from **15 September through 13 December 2026 inclusive** by the Telangana Housing Board and TGIIC. Include amendments through the outcome cutoff. Review the full public notice index for each issuer. If a window yields no verifiable example, check the latest accessible earlier Hyderabad campaign back to 1 January 2025. Label it historical and keep it outside the window totals. If the index is incomplete, publish the verified subset and mark the denominator unknown. [Housing Board auctions](https://tghb.telangana.gov.in/auctions) · [MSTC Telangana notifications](https://www.mstcecommerce.com/auctionhome/govts/index.jsp)
3. **Upcoming offers and other sources.** Keep new offers from the three main issuers in a dated supplement. Recheck active notices daily and flag listings last verified more than one day ago. Review one source each for banks, tribunals, insolvency and publicly advertised private sales. Record the source, period, latest successful check, reuse status and access gap. Use links alone where required. Keep secondary coverage labeled as sampled.
4. **Reconcile independently.** Before importing, record issuer, notice version, original lot number, parcel or bundle, session, source URL and page. Match each entry to one stable attempt ID. Consolidate duplicate listings across portals. A correction retains the attempt ID and creates a new terms version. A reoffer links a new attempt to the prior parcel. Store both effective date and first public date.

Extend the current auction list, detail and worksheet routes. Add `GET /api/v1/auctions/coverage` for issuer, period, land class, check time, source links and the following counts. Compute them from the same snapshot as the calendar.

| Measure | Calculation |
|---|---|
| Inventory capture | Distinct matched attempts divided by independently enumerated in-scope attempts. List misses, extras and duplicates. A complete window requires exact reconciliation. |
| Outcome completeness | Attempts with verified award or final no-award divided by all attempts that reached their auction session by the cutoff. Reconcile withdrawals, postponements, pre-session cancellations and future lots separately. |
| Accepted-price coverage | Verified awards with a documented accepted amount divided by all verified awards. Retain the original currency and unit basis. |

Show counts beside each fraction. A verified empty window displays zero offers. A missing denominator displays unknown. Neither produces a percentage. A reported high bid alone leaves award status unresolved. Keep no bids, rejection, cancellation, award, later default, payment and registration as distinct events. A later default preserves the original award.

**Phase 6 tests.** Add `tests/test_phase6.py` and browser checks to CI. Reconcile the control and reviewed issuer samples. Exercise an equal-count lot substitution, two portals listing the same lot, a multi-parcel bundle, reoffer, date-only deadline, corrected terms, stale worksheet version, single-bid cancellation, withdrawal, unresolved high bid and an award followed by default. Confirm that missing prices stay blank and that a failed source check preserves the previous check time.

### Resale research and model decisions

Start with Ameenapur because it has the newest candidate sale. Recheck Yapral and Kapra/Vampuguda in parallel. The starting samples contain ten candidate histories across 29 records. Each area has zero matching quarters a year apart. All six estimates are withheld. [Three-area audit](./AMEENAPUR_RESALE_AUDIT.md)

By 8 January, review available registered transactions and official quarterly medians from January 2018 through the last complete quarter available. Check the open-data catalogue, registration records and attributable project filings for each area. Log observed, suppressed, partial, missing and verified-empty quarters. Registry replies are optional inputs. Record the findings even if no reply arrives. [Telangana Open Data](https://data.telangana.gov.in/data.json) · [Registration & Stamps](https://www.telangana.gov.in/departments/revenue-registration-and-stamps/) · [TG RERA](https://rerait.telangana.gov.in/SearchList/Search)

For each area, retain dated, independent, reusable vacant residential sales with a documented extent, interest and consideration. Use a consistent size band. Keep official aggregate medians at their stated geography and band. The existing aggregate intake supports research only. Exclude stamp valuations, asking prices and auction bids from resale labels.

| Target | Experiment and decision |
|---|---|
| Current registered rate | Compare a regularized regression with a recency-weighted local median and the Phase 5 transfer baseline on the same later sales. Report ₹/sq yd, date, eligible count and 80% range if approved. |
| 12-month resale change | Fit a regularized regression to predict the unit rate four quarters ahead. Test whether dated planning milestones improve on price history alone. Compare both with holding the origin rate constant. Require at least 12 comparable quarters and two disjoint year-ahead tests. Show origin, target quarter, percentage change and range only for a passing segment. |
| Award probability | Use whole releases with known award and no-award outcomes. Compare a probability model with prior segment award frequency. Require lower Brier score and calibration within the tolerance locked in 6.1. |
| Price conditional on award | Score only verified accepted amounts. Compare with reserve and prior comparable awards. Reported high bids remain a separate historical benchmark. |

Before opening holdouts, freeze sample and independent-group minimums, freshness, absolute error and interval-width limits per segment. Split fitting, calibration and testing chronologically. Keep related parcels, acquisitions and reoffers together. Respect publication dates for all inputs, including planning events. Hold out the destination geography when testing transfer.

Price models need at least **10% lower median absolute percentage error** than the strongest applicable baseline and **75–85% measured coverage** for a nominal 80% range. Each published target also needs eligible reuse, a passing independent prospective review, source links and an expiry date. An unset threshold, unavailable outcome or inadequate sample withholds that target. Record the reason and leave unmeasured scores empty. [Release checks](./PHASE_4_RELEASE_AND_RESEARCH.md)

A new 12-month prediction issued in December 2026 targets 2027 Q4. It cannot mature by project close. Without an eligible earlier timestamped prediction and verified outcome, the final release will show dated evidence and the forecast gap.

**Required model deliverable.** Provide a repeatable offline evaluation command and a signed-off decision table, even if all targets are withheld. For each area or issuer segment record the target, unit, snapshot, eligible and excluded counts, cutoff, baseline, test periods, measured errors, interval coverage, decision and reason. Test the workflow with labeled fixtures for a passing current rate, a failed trend, a future planning approval, an incomplete auction release and a missing prospective result. Report real performance only on observed outcomes.

## Phase 7 · Release and closure

**Acceptance on the release candidate.** Add `tests/test_phase7.py` and browser checks. Run all Python phase tests, all Node map tests and JavaScript syntax checks in CI. Preserve the following evidence in the final report.

| Check | Pass condition |
|---|---|
| User journey | Desktop hover, keyboard, mobile tap and rapid selection show the correct source and status. Disable Google Maps and repeat using Overview and the list. Open an issuer notice and verify a worksheet result by hand. |
| Data and recovery | Replay the frozen imports twice with identical IDs and counts. Reject a broken update. Restore a backup into a clean store and compare hashes. Expired and withdrawn figures disappear while evidence remains readable. |
| Performance | On a documented setup, send 1,000 requests across the three area evidence endpoints with 10 concurrent clients. Require zero errors and p95 below 500 ms, excluding map tiles. |
| Geographic accuracy | Report reachable wards and validated area by class and target separately. For a majority claim require over 50% of eligible mapped core area overall and over 50% within at least 151 of 300 wards. Test exact thresholds, missing land use and excluded fringe. Unresolved denominators remain unmeasured. Points contribute no polygon area. |
| Public operation | Verify a production serving path, working source refresh, recovery, approved costs and an operator for live updates. For public Google Maps, verify a restricted production key, quotas and billing alerts. The overview can run independently. |

**Final handoff.** Record the exact Git revision, snapshot hashes, coverage and exclusion counts, per-target decisions, test results, measured latency, recovery result, known limitations and run instructions. State whether the resale forecast and majority-coverage goals were achieved. Select exactly one delivery outcome by **18:00 IST on 5 February 2027**.

1. **Public release.** Core acceptance and public operation pass. Deliver the tested URL, version tag and handoff report.
2. **Local release.** Core acceptance passes and public operation remains unavailable. Deliver the same tagged build with a clean-start demonstration, a dated snapshot and the handoff report. Record public launch as unmet.
3. **Release withheld.** A core check fails or a material data defect remains. Deliver the last verified revision, reproducible failure cases and a closure report identifying unmet objectives.

Core acceptance requires the Phase 6 tests, a documented verdict for every source and target, and the first four Phase 7 checks. Report each issuer's actual capture fraction or the reason it remains unknown. After handoff, the operator owns routine refreshes for a live release. New issuers, geographies and model experiments require a separate project decision. Phase 7 is the final phase.
