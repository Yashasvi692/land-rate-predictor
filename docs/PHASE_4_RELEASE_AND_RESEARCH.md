# Phase 4 · Estimate releases and prospective auction research

## Decision on 13 December 2026

| Target | Current decision | Evidence required |
|---|---|---|
| Yapral current registered rate | Map shows the dated sales and withholds the price. Four candidate histories remain and vacancy is unverified in all four. | Recent, independent, reusable vacant residential resales. The Registration & Stamps request is awaiting a reply. |
| Yapral 12-month trend | Map withholds the forecast. Three of 35 reviewed quarters have candidates, with no observed year-apart pair. | A reusable, consistent plot-size series with recurring observations and held-out year-ahead outcomes. |
| Kapra/Vampuguda resale | Research audit. Two neighboring plots sold to one buyer on one day, in a single observed quarter. | Additional recent, independent resales with documented reuse. |
| Kokapet/Raidurg reported high bid | Research workflow ready. Awaiting an eligible future notice and later outcomes. | A reviewed complete lot list and timestamped notice for a comparable large development-site release. |
| Accepted price and award probability | Withheld. | Verified awards and complete denominators including unsuccessful and unknown attempts. |

The official December HMDA notice lists Khanamet, Mokila, Shabad, Turkayamjal and Kistareddypet. Khanamet has a scheduled 14 December session. It is outside the audited Kokapet/Raidurg cohorts. The latest Kokapet notice located in the issuer archive was for 27 November. October reporting describes planned Raidurg parcels. I could confirm no later eligible session in the official notices checked on 13 December. Synthetic cases exercise both workflows. They contribute no Hyderabad model-performance evidence. [HMDA December notice](https://www.hmda.gov.in/wp-content/uploads/2020/07/HMDA-e-Auction-Notification_December-2026-%E2%80%93-English.pdf#page=1) · [Khanamet schedule](https://www.hmda.gov.in/wp-content/uploads/2020/07/Khanamet-Brochure-December-2026.pdf#page=13) · [Kokapet November schedule](https://www.hmda.gov.in/wp-content/uploads/2020/07/Neopolis-02-11-2026.pdf#page=11) · [MSTC Telangana issuer portal](https://www.mstcecommerce.com/auctionhome/govts/index.jsp) · [Raidurg plans](https://hyderabadmail.com/raidurg-tgiic-land-auction-knowledge-city-2026/)

[Phase 4 spec](./PHASE_4_SPEC.md) · [Yapral audit](./YAPRAL_PHASE_4_AUDIT.md) · [Kapra/Vampuguda audit](./KAPRA_VAMPUGUDA_RESALE_AUDIT.md) · [Historical outcomes](./PHASE_3_BENCHMARK.md)

## Review and serve an estimate

Check the active decisions and publication history with the same SQLite file used by the local server. The manifest describes a precomputed estimate after an offline review. The publisher checks identified source records and report metadata. Preparing a valid file requires the reviewed data, evaluation and prospective follow-up in the specification.

```sh
python -B resale_releases.py status
python -B resale_releases.py history
python -B resale_releases.py publish reviewed-release.json
python -B resale_releases.py withdraw current_rate --reason "Review updated evidence"
python -B resale_releases.py restore RELEASE_ID
```

| Manifest keys | Intake requirements |
|---|---|
| `target`, `area_id`, `land_class`, `snapshot_id`, `dataset_sha256`, `model_version`, `config_version` | Match the active evidence ID and vacant-residential class. Link the independently evaluated dataset and model versions. Targets are `current_rate` and `resale_12m`. |
| `sample_kind`, `reference`, `size_band_sq_yd`, `cutoff`, `as_of`, `valid_through` | The deed-backed pilot accepts reviewed `observed` data for a `reference_plot`. Supply an increasing plot-size band and ISO dates. Expiry must be within the freshness budget. |
| `comparables`, `reuse_review` | Each comparable identifies an active snapshot `observation_id`, `independent_group` and `first_public_on` date. It must be a distinct eligible vacant sale in the band, known by cutoff. Link the recorded reuse review and include approvals for `storage`, `analysis` and `public_display`. |
| `thresholds`, `evaluation` | Freeze minimum independent comparable counts, held-out observations and groups, maximum evidence age, median absolute ₹/sq yd error and interval width. Supply dated fitting, calibration and held-out folds, the strongest baseline, measured median errors, interval hits and a prospective review link. The gate verifies disjoint test periods, at least 10% relative error reduction and observed coverage of 75–85% for a nominal 80% range. The trend additionally requires at least 12 observed comparison quarters, two disjoint year-ahead tests and a prospective outcome four quarters after its capture. |
| `estimate` | Positive `point`, `lower` and `upper` values in ₹/sq yd. The width must meet the frozen limit. Supply `origin_rate` for a year-ahead percentage change. The target quarter is four quarters after the issue quarter. |

The active evidence ID and latest release decisions are read in one database transaction. Publishing, withdrawing and restoring append to the history. A failed review leaves the current release in place. A changed snapshot, expiry or withdrawal returns dated evidence and null numbers for the affected target. The map rechecks a displayed release each minute while visible and on return to the page. It hides unconfirmed figures during a refresh and retains dated evidence if that refresh fails. Quarterly aggregate review is currently available through the offline audit. The public publisher in this increment verifies individual reviewed deeds. [Synthetic manifest and HTTP cases](../tests/test_phase4_releases.py)

## Capture and score a reviewed auction notice

```sh
python -B auction_shadow.py capture reviewed-notice.json
python -B auction_shadow.py outcome RELEASE_ID reviewed-outcome.json
python -B auction_shadow.py report RELEASE_ID
python -B auction_shadow.py report RELEASE_ID --as-of 2026-12-13T18:00:00+05:30
```

- A notice supplies `release_id`, `issuer`, `notice_version`, `notice_url`, `notice_published_at`, `lot_count` and all `lots`. Each lot has `attempt_id`, `parcel_id`, `area`, `starts_at` and, for a reoffer, the prior attempt ID. Comparable lots have acreage, reserve, `unit` of `inr_crore_per_acre`, and a reviewed comparison note confirming that use, scale and terms fit. Outside lots stay in the record with a reason for withholding.
- Capture uses the system time and is accepted only after publication and before the first session. Record the complete notice, its content hash, model version, training-data hash and the earlier comparable parcels. The candidate is the new reserve multiplied by the previous comparable median high bid divided by that release’s reserve. The advertised reserve and prior local median are frozen as separate baselines. A repeated identical capture returns the saved record. A changed notice cannot replace it.
- An outcome supplies `attempt_id`, `state`, `source_published_at`, `source_url`, price `unit`, `reported_high` and `accepted_price`. Null means a price remains unverified. A follow-up or correction gives the latest revision number as `supersedes`. The report replays the outcome versions reviewed by its cutoff and scores the same verified comparable high bids for all three methods. No bids, cancellations and rejected bids are reported separately and omitted from error calculations. Award, payment and registration evidence remains distinct from the reported high.
- The operator journal defaults to a local, ignored SQLite file. The public HTTP service has no route to its predictions. Keep synthetic runs in separate scratch databases. The capture comparison checks use the source dates and the selected parcel cohort. Forecast accuracy begins with a real capture and a later observed outcome. [Synthetic notice and outcome cases](../tests/test_phase4_auction_shadow.py)

Run `python -B -m unittest discover -s tests -p 'test_phase*.py' -v` and `node --test tests/test_phase4_panel.js` to verify the release, replay and map paths.
