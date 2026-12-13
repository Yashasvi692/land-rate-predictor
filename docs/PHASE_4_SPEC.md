# Phase 4 · Resale estimates and validation on the map

A visitor can select Yapral and see what the records support for a current rate and a 12-month resale trend. Each published estimate links to dated evidence and validation results. When the evidence is insufficient, the panel shows the specific gap. An operator can reproduce that decision and withdraw a release. This specification uses the 13 December 2026 evidence snapshot.

The primary unit is ₹/sq yd for privately resold vacant residential plots in Yapral revenue village. The auction experiment runs alongside the resale work. Its first target is a **reported high bid** for a comparable Kokapet or Raidurg development site. An investor’s affordable bid continues to come from the existing worksheet and their cash-flow assumptions. [Development specification](./DEVELOPMENT_SPEC.md) · [Phase 3 benchmark](./PHASE_3_BENCHMARK.md)

The initial [Yapral audit and map delivery](./YAPRAL_PHASE_4_AUDIT.md) records the source checks, intake results and tests for the two evidence states.

The [release and prospective research runbook](./PHASE_4_RELEASE_AND_RESEARCH.md) records the readiness decisions and operator commands.

## 1. What a visitor should see

| Selection | Required behaviour |
|---|---|
| Yapral with the Phase 3 seed | Show “Current registered rate — insufficient recent comparable sales” and “12-month trend — insufficient comparable quarters.” Show four candidate parcel histories, three observed quarters out of 35 reviewed, last candidate sale on 12 May 2022, and vacancy unverified for all four. A visitor can open the deed behind a dated observation. |
| Current rate qualifies on its own | Show the dated estimate in ₹/sq yd, plot class, size band, distinct comparable count, latest comparable date, range, sources and evaluation summary. The forecast tile gives its own eligibility reason. |
| A 12-month forecast qualifies | Show the reference quarter and target quarter, estimated change, predicted rate and central 80% prediction range. State whether the estimate refers to a reference plot or the median of a village and size band. The validation details show actual held-out error, observed interval coverage, test dates and sample size. |
| Another locality or auction lot | Show evidence at its documented geographic precision. A new area with no reviewed sales gets an explicit coverage state. Auction reserves, reported highs and any user-controlled scenario each have their own label. Remove the legacy automatic extrapolation from production estimate cards and charts. |

Hover and keyboard focus preview the same summary. Click, Enter or tap pins details and evidence links. The overview map and list support the same actions without Google Maps. Rapidly switching localities must never show the prior selection’s results. A failed request has a retry state so it can be distinguished from a successful lookup with sparse data.

## 2. Resale intake and targets

The enquiry for a free, de-identified extract from Telangana Registration & Stamps was sent on 13 December 2026. It covers January 2018 through the latest complete quarter. Record the response, source version, period provided, coverage and permission for storage, analysis, model evaluation and public display. Maintain a citation-only record when reuse is unresolved. [Yapral pilot and enquiry](./YAPRAL_RESALE_PILOT.md)

| Input | Minimum usable content | Deliverable |
|---|---|---|
| Individual deeds | Registration date, stable de-identified deed and parcel references, village, land use and vacancy at sale, transferred area and unit, tenure/share, resale classification and declared consideration. Review bundled transfers, subdivisions, first allotments, related-party sales and stamp-value matches. | Reconciled counts from received rows to eligible distinct plots, with exclusions. For an eligible transfer, unit consideration equals total consideration divided by transferred sq yd. |
| Official quarterly aggregates | Village and boundary version, quarter, consistent vacancy/class and size band, count, median **unit** consideration, unit, geographic coverage and suppression rules. Seek the 25th and 75th percentiles. | An area-and-size-band series. Keep a withheld cell, a missing quarter, an incomplete extract and a confirmed complete quarter with zero eligible sales distinguishable. A median total price divided by a median area cannot establish the median unit price. |
| No usable extract | Record what was available, what failed review, latest observation and next source or locality to audit. | A dated Yapral feasibility decision. Kapra/Vampuguda can enter a separate audit while Yapral remains browsable. |

For the **current rate**, estimate registered unit consideration for a reference class/size at an as-of date. Compare against the recency-weighted median of eligible local comparables and a simple size/location regression where possible. For the **12-month trend**, hold the reference class/size constant, predict its unit rate four quarters ahead, and derive percentage change against the documented origin rate. Use a no-change forecast as the first comparator. Different plots can contribute to each quarter. An aggregate source supports a group-level target. Stamp-duty guidance, asking prices and auction prices stay identified by their own price types.

## 3. Model evaluation and release decision

1. **Qualify the data.** Look for 12–16 quarters with recurring comparable resales and at least two non-overlapping 12-month evaluations for the trend. Assess freshness and independence of parcels, layouts and periods. The current-rate decision uses its own recent-sale evidence and chronological tests. Before opening a final test set, record each segment’s minimum independent counts, freshness limit, maximum acceptable absolute error in ₹/sq yd and interval width. An unset limit or an unassessable sample keeps that target in research.
2. **Freeze the experiment.** Register target, features, eligible population, time cutoffs, grouping, benchmarks and thresholds with the versioned inputs. Separate fitting, interval calibration and final testing chronologically. Respect both effective date and first public availability. Keep shared parcels or projects together where they would leak outcomes. For new areas, also hold out the proposed geography.
3. **Try the simplest candidate first.** Fit regularized regression on suitable plot or quarterly features. Compare a model with and without dated planning events such as a transport approval or opening. A proposal enters at its first public date, with status as known then. Keep the feature only if it improves later predictions. Try CatBoost only if the independent sample supports a meaningful comparison.
4. **Score like for like.** Compare candidates and baselines on the same eligible cases and report the share withheld. Score percentage error on positive unit *rates*, rupee error per sq yd, signed bias and trend error in percentage points. Report counts and errors for each period and geography as well as pooled results. Use the strongest applicable simple baseline for the release comparison.
5. **Apply the proposed release gates.** Aim for at least a 10% relative reduction in pooled median absolute percentage error and 75–85% measured coverage for a nominal 80% range. Report coverage uncertainty, observed width and any material degradation by segment. A perfect baseline leaves no relative gain to claim. Failure of a price, uncertainty, sample or reuse gate produces a recorded reason. A passing historical result proceeds to timestamped internal predictions and review against later outcomes before public release. [Project release criteria](./DEVELOPMENT_SPEC.md)

For a prospective resale run, freeze the prediction on its issue date using only records available that day. Save the capture time, origin rate and its evidence date, target quarter, range, comparable set and baseline. The target is four quarters after the issue quarter. A forecast issued in the quarter ending in March targets the quarter ending the following March. Score it when that quarter’s reviewed sales or official aggregate become available. If the cell is suppressed or the extract is late, record the outcome as unavailable or pending, respectively. Append corrections with their publication dates so both the original and revised scores can be reproduced.

## 4. Prospective auction experiment

Select an upcoming development-site release only if its issuer, use, scale and terms fit the audited cohort. Before the first auction session in IST, freeze the lot list, notice version, information cutoff, model/data versions, per-lot prediction or reason for abstaining, reserve and prior-local benchmark. Use a trusted capture time, an immutable snapshot and one original entry per release/lot/model. Keep the full release together, including reoffers linked to prior attempts.

After the auction, append source-dated outcomes and score comparable high bids against both benchmarks. Record no bids, rejected bids, confirmed awards, payments, cancellations, defaults and unknown results separately. An accepted-price model needs verified awards. Award probability needs a complete release denominator with known award/no-award outcomes, comparison against prior award frequency using Brier score, and calibration checks. Both are independent release decisions. Reported-high-bid predictions stay in the research view. [Auction evidence and limitations](./PHASE_3_BENCHMARK.md)

If no qualifying release occurs during development, demonstrate capture and scoring with labeled test fixtures and record “awaiting eligible release” for the live experiment. A genuine prospective result requires a dated prediction recorded before the event and a later observed outcome.

## 5. Service and release contract

Extend the existing Python service, reviewed SQLite snapshots and JavaScript map adapters. Run evaluation offline and serve precomputed results. Keep the existing evidence and auction worksheet endpoints compatible. [Current server](../server.py) · [Reviewed resale import](../resale.py)

| Interface or record | Contract |
|---|---|
| `GET /api/v1/areas/{id}/estimates` | Return the selected area, class, evidence snapshot and two independently resolved targets, `current_rate` and `resale_12m`. Each includes public status, reason, as-of date, latest comparable, count and source references. A published target adds unit, point, interval, horizon where applicable, release ID and evaluation reference. Withheld targets carry null numeric estimates. A known area without eligible data returns 200. An unknown ID returns 404. |
| Candidate, release and evidence records | Store target/segment, dataset hash, model/config version, cutoff, reference class, interval definition, applicable thresholds, fold metrics, reviewed sources, comparable IDs or aggregate cells and decision. A research candidate can be replayed from its referenced versions. Shadow values stay internal. |
| Publication and withdrawal | Publish reviewed estimates atomically. Reject a release built for a different snapshot or segment. A correction, stale input or withdrawal suppresses affected figures, including cached cards. Readers retain dated evidence and the reason. Retain the release history. Restore an earlier release only after rechecking its eligibility against the active evidence. |

## 6. Delivery order and acceptance

| Work package | Depends on | Demo or acceptance evidence |
|---|---|---|
| **4.1 · Intake and eligibility** | Existing seed and enquiry | Reproduce the four-history verdict and publish a quarter-by-quarter coverage report for each input received. Record external data availability separately from engineering progress. |
| **4.2 · Map and release controls** | Seed and target contract, can overlap 4.1 | Ship a working estimates endpoint and evidence panel on both map views. Using test fixtures, demonstrate current-only, fully qualified, stale and withdrawn states, then recover the last eligible snapshot. |
| **4.3 · Historical resale evaluation** | Reusable recent records for the target | Deliver a reproducible comparison to the baselines and a decision per target. If the data fail intake, deliver the failed criteria, counts and next audit location. |
| **4.4 · Internal predictions and review** | Versioned recorder. Real scoring additionally requires an eligible future event and later outcome | Demonstrate replay and protection against late capture. For each eligible target, retain live evidence of capture and score outcomes when they mature. Publish a model only after its release review passes. |

**Phase acceptance tests** belong in `tests/test_phase4.py` and the existing phase CI. Cover the real Yapral seed, bad units, suppressed versus verified zero quarters, unknown vacancy, aggregate-only inputs and denied or unknown reuse. Exercise future-dated planning information, repeated parcels, train/calibration/test boundaries, insufficient sample size and interval failure. Exercise every public state, lookup errors, stale cache invalidation, duplicate capture, a late prediction, a corrected outcome, failed publication and rollback. Browser acceptance covers hover, keyboard, touch, fast selection changes and the overview fallback. Mark fixtures separately from observed Hyderabad results.

**To close Phase 4**, record the intake result, per-target eligibility, tests, any live predictions awaiting outcomes and the exact public map behaviour. A working evidence panel and a reproducible decision to withhold can complete Phase 4 engineering. A public-model launch and its measured results are recorded separately. [Expansion and launch plan](./FUTURE_PHASES.md)
