# Parcel Atlas development roadmap

This roadmap turns the [product proposal](./PRODUCT_SPEC.md), [free-data audit](./FREE_DATA_AUDIT.md), and [Yapral resale pilot](./YAPRAL_RESALE_PILOT.md) into deliverables. The [development specification](./DEVELOPMENT_SPEC.md) defines the requirements and release gates.

The primary product is a map of **current registered land rates and 12-month resale trends**, starting with vacant residential plots in Yapral. Auction discovery covers the wider Hyderabad Metropolitan Region and all land types. Kokapet is the first historical bid experiment, with Raidurg as a second test area. The two tracks share source records and map infrastructure. Their price targets and release decisions are independent.

| Phase | Work | Demos and milestone | Completion criteria |
|---|---|---|---|
| **1 · Yapral evidence pilot** | Add the reviewed sale data contract, repeatable import, source links, quarterly coverage report and an evidence layer to the existing map. Record four example parcel histories from the pilot. Prepare a free data request for the registry. | **A visitor can select Yapral and inspect a dated sale and its source. An operator can import a corrected batch and reproduce the coverage report.** | Verified example prices and rate conversions match source documents. Reruns preserve counts. Parent/child parcels, stamp value and deed consideration, and sparse/unknown quarters pass the checks in the spec. The map identifies the four histories as audit examples and shows insufficient history for current and future estimates. |
| **2 · Auction discovery and worksheet** | Add first-party HMDA, Telangana Housing Board and TGIIC inventory. Add permitted bank, tribunal, and insolvency sources to the monitoring register. Build the calendar, lot page, status history and budget worksheet. | **A visitor can find a verified upcoming lot by location, deadline and land type, then calculate the highest allowed bid under their assumptions.** | A manually reviewed notice set passes lot coverage, amended schedules, duplicates, auction lifecycle, price units and payment tests. Exercises include residential, commercial, agricultural, industrial and mixed-use examples, using historical or labeled test fixtures if a class has no active offer. Direct original issuer links work. |
| **3 · Historical price experiments** | Build a Kokapet high-bid data set by release, then use Raidurg to test transfer. Research accepted awards and no-award outcomes. Audit the Yapral data intake. If enough reusable labels arrive, fit current-rate baselines and a 12-month no-change baseline. | **One reproducible auction benchmark report and a Yapral resale feasibility verdict.** | Reproduce the audited Kokapet benchmark on the same included lots before trying richer features. Publish sample sizes, exclusions, held-out releases, errors, and an explicit evidence/experiment/release verdict for each target. A verdict of insufficient resale evidence completes this phase's assessment. |
| **4 · Validated predictions on the map** | Run chronological evaluation, then save candidate predictions internally before outcomes arrive. Publish the first qualifying model. Keep a resale pilot in Yapral when the data passes. A qualifying auction model may ship first. | **A visitor sees the measured price range, evidence date, comparable count and evaluation results for the first qualifying target.** | Apply the forecast release gates in the spec to each target and segment. Test low coverage and old data, snapshot recovery, and the option to withdraw a failed model release. If neither target passes, retain the evidence and auction experience and record the unmet gate. |
| **5 · Replicate resale estimates** | Audit Kapra/Vampuguda and a western market. Test one geography and land class at a time. | **A coverage matrix shows where current rates and 12-month forecasts qualify.** | Publish source counts, time and geography holdouts and an independent decision for each target. |
| **6 · Expand auction coverage** | Audit additional issuers and land classes, reconcile their lots and follow complete releases to outcomes. | **A bidder can see which issuers and periods the calendar covers and how many lots have a verified outcome.** | Reconcile each batch with original notices. Award probability and conditional accepted price each need a prospective evaluation before release. |
| **7 · Launch and operate** | Publish ward and eligible-area coverage, deploy the map and exercise source refresh and recovery. | **A public beta has measured coverage, access, performance and recovery results.** | Pass the operational checks. Apply the majority-city gate separately for each land class and valuation target. |

The [final delivery specification](./PROJECT_COMPLETION_SPEC.md) sets the remaining scope for Phases 6 and 7. The project ends **5 February 2027 at 18:00 IST** with a public release, a reproducible local release or a documented decision to withhold release. The closing report records whether the forecasting, city coverage and public launch goals were met. [Phase 4 release rules](./PHASE_4_SPEC.md) · [Phase 5 delivery](./FUTURE_PHASES.md#phase-5-delivery)

## Order and effort

Plan **1–2 development weeks for Phase 1**, **2–4 for Phase 2**, and **1–2 for the first Phase 3 auction benchmark** for one developer working on the existing project. These are planning estimates, assuming local development and manual review of a small source set. Data release and model evaluation depend on records being made available. Phase 4 dates are conditional on the evaluation windows and any time needed to observe prospective outcomes. Phase 5 proceeds in batches, starting with residential resale evaluation.

Begin the free resale data work in Phase 1 and keep it active through the auction beta. The auction benchmark can proceed as soon as the source and outcome model exists. If Yapral receives eligible data early, the resale baseline can start without waiting for the auction calendar. If Yapral sources stay sparse, test Kapra or Ameenapur with the same review rules. Late arrival of usable labels does not prevent shipping source-linked evidence.

## Phase 1 backlog

| Order | Task | Acceptance |
|---|---|---|
| 1 | Define the evidence, source and location identifiers and table constraints. | A genuine deed, its parent parcel, a registry amendment and a source version can each be identified independently. Missing vacancy or geometry stays explicit. |
| 2 | Assemble a review batch from the Yapral pilot. | The latest candidate resale from each of four histories lands in three completed quarters within the pilot window. Older linked deeds and exclusions are visible to reviewers. |
| 3 | Build the import, review and report commands. | Validate rows with actionable reasons. Reimporting the identical batch yields the same public snapshot and quarter counts. A broken batch leaves the last published snapshot readable. |
| 4 | Wire the evidence endpoints and Google map, overview map and list. | Mouse hover previews, keyboard focus offers equivalent information, and click/tap pins a panel with date, price kind, extent and source. Yapral uses locality-level geometry unless a better source is available. |
| 5 | Run the acceptance scenarios and demo. | Demonstrate source-to-card traceability, a correction and a missing-history state. Record whether a free extract or village-quarter aggregate has been located, what reuse it permits and any remaining acquisition dependency. |

The first release within the workspace is Phase 1. User accounts, hosted infrastructure, model serving and public rollout become relevant only when their milestones require them.


## Running Phase 1 locally

Start the demo with `python -B server.py` and open http://127.0.0.1:54690/. If that port is already occupied, use `python -B server.py --port 54691`. The first start publishes the reviewed [Yapral CSV](../data/yapral-sales.csv) to the local SQLite store.

Use `python -B resale.py report` to inspect evidence and quarter counts. To publish a correction, edit a copy of the reviewed CSV and run `python -B resale.py import reviewed.csv --through 2026-Q3`, using the last complete quarter relevant to the batch. The importer expects the full reviewed dataset for the new snapshot. An identical batch leaves the active version unchanged. Pass `--complete-quarter YYYY-Qn` only when the batch has independently verified complete extract coverage for that quarter. Rerun the prior reviewed batch to restore its snapshot.

The seed reflects four audited Yapral plot histories. The records are suitable for checking the evidence workflow. Registry-wide sampling, vacancy confirmation, and training reuse remain open. [Draft data enquiry](./YAPRAL_RESALE_PILOT.md)


## Phase 2 auction beta

Open `/auctions.html` and filter the calendar by place, land class, issuer, interest, date or reserve budget. The public [December HMDA notice](https://www.hmda.gov.in/wp-content/uploads/2020/07/HMDA-e-Auction-Notification_December-2026-%E2%80%93-English.pdf) lists 110 lots. The [reviewed catalog](../data/auctions.json) covers all 110 and stores selected historical offers separately. Registration is date-sensitive in IST. Date-only deadlines retain the date from the notice and the app links to the issuer for exact cutoffs.

The catalog uses curated notices and result references. Add a new notice to the reviewed JSON with a unique attempt ID and stable parcel ID. Reoffers link to earlier attempts. Append amendments and outcomes as dated events with unique IDs and source links. An identical event can be delivered twice without duplicating history. Run the phase tests whenever changing a notice. Update the review date after checking the issuer. Coverage outside the audited HMDA release is selective. Bank and tribunal portals remain links in the source register.

The worksheet covers cash purchases with verified price basis, EMD treatment and standard installment terms. Enter an all-in budget, cumulative cash limits, explicit costs and expected exit proceeds. The calculator treats deposit and fee as cash due upfront, credits the deposit at the final payment, and uses early installment offsets for planning. Confirm actual working-day deadlines against the offer letter. Several historical and mixed-basis lots have incomplete terms and show the source record only.

Run both phases with `python -B -m unittest discover -s tests -p "test_phase*.py" -v`. The Phase 2 cases cover the 110-lot match, IST deadlines, amendments, deduplication, reoffers, missing outcomes, conditional bid calculations and the versioned API.

## Phase 3 historical benchmark

The [benchmark report](./PHASE_3_BENCHMARK.md) records the Kokapet reproduction, Raidurg transfer tests, and Yapral resale decision. Run `python -B benchmark.py` to reproduce the table.
