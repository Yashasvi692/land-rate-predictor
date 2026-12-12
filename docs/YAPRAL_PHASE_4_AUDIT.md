# Yapral resale audit · Phase 4

**Decision on 13 December 2026.** Yapral can show dated resale evidence for individual plots. The reviewed sample supports neither a current registered rate nor a 12-month resale trend. The current-rate panel gives the recent-comparable gap, and the trend panel gives the lack of comparable quarters.

## Evidence and exclusions

| Check | Result |
|---|---|
| Reviewed deeds and title records | 12 records across four publicly viewable parcel histories. Four latest candidate sale deeds, five earlier records and three exclusions covering an agreement with possession, a gift and a development agreement. |
| Quarterly coverage | 35 completed reporting quarters from 2018 Q1 through 2026 Q3. The sample has two latest candidates in 2020 Q1, one in 2021 Q4 and one in 2022 Q2. The latest candidate is 12 May 2022. |
| Comparability | Vacancy at the date of sale is unverified for all four candidates. Plot 187 has an earlier possession agreement and a consideration equal to the stamp valuation. Two of the four candidates involve a changed extent. Model reuse of the deed sample remains unverified. |
| Year-ahead evaluation | Zero observed candidate quarter pairs exactly four quarters apart. Confirmed vacancy, recent sales and comparable year-ahead outcomes are needed before a price or a tested forecast range can be shown. |

The history count uses one latest candidate per plot or transferred portion inside the review window. Earlier records remain available as evidence. The unknown quarters have no verified complete extract. A confirmed complete extract with no candidate rows has a separate state. [Reviewed CSV](../data/yapral-sales.csv) · [Source extracts and parcel review](./YAPRAL_RESALE_PILOT.md)

## Public data checked

| Source | Audit result |
|---|---|
| Telangana Open Data. **Extent Wise Documents Registration Data (Non-Agriculture)**, metadata ID `5bb49810-d8fb-47be-8f50-0eb5568acf04` | The catalog reports June 2023 through December 2024 and 19 monthly files. The December CSV includes 64 Malkajgiri SRO rows labeled as plots. Its columns give office, property type, extent, unit, date, count and registration revenue. It has no Yapral/village key, recorded consideration, transaction identifier or resale classification. This is an office-level activity series. [State catalog](https://data.telangana.gov.in/data.json) · [December extent CSV](https://data.telangana.gov.in/sites/default/files/uploaded_resources/sro-wise-property-stats_2024_12.csv) |
| Telangana Open Data. **Documents Registration Data (Non-Agriculture)**, metadata ID `c3d1e369-b5f4-4426-8459-b5831f6648e2` | The December CSV gives registration counts and revenue by SRO/day across document types. Its revenue column measures the administration’s collections. [December registration activity CSV](https://data.telangana.gov.in/sites/default/files/uploaded_resources/etaal-state-count_2024_12.csv) |
| Registration & Stamps, Bhu Bharati and TG RERA | Registration & Stamps provides document verification and copies. The Bhu Bharati lookup provides stamp-duty reference values. TG RERA supports project-level document checks, which is how we traced the seed parcel histories. The reviewed public sources have yielded no reusable Yapral deed extract or quarterly unit-consideration series for privately resold vacant residential plots. [Registration & Stamps](https://www.telangana.gov.in/departments/revenue-registration-and-stamps/) · [Bhu Bharati stamp-duty lookup](https://bhubharati.telangana.gov.in/viewMarketValueLandStampDuty?lang=en) · [TG RERA project search](https://rerait.telangana.gov.in/searchlist/search) |

The enquiry was sent to the Commissioner and Inspector General’s office at Telangana Registration & Stamps on 13 December 2026. It asks for a free, de-identified extract from 2018 through the latest complete quarter, or a quarterly table of registered unit consideration by consistent plot-size band. The parallel [Kapra/Vampuguda audit](./KAPRA_VAMPUGUDA_RESALE_AUDIT.md) applies the same review window and selection rule. [Department directory](https://www.telangana.gov.in/departments/revenue-registration-and-stamps/) · [Original enquiry draft](./YAPRAL_RESALE_PILOT.md#the-next-free-data-to-seek)

## Reproduce and review

```sh
python -B resale_audit.py --as-of 2026-12-13
python -B resale_audit.py --as-of 2026-12-13 --database resale.sqlite3
```

The first command audits the checked-in seed and the second reads the active SQLite snapshot. The report carries the snapshot hash, the list of selected candidate deed IDs, exclusions, quarterly coverage and the two public readiness decisions. The benchmark history remains reproducible through its own command. [Phase 3 benchmark](./PHASE_3_BENCHMARK.md)

When an official aggregate arrives, use `python -B resale_audit.py --aggregates reviewed-series.json` to review one village and size band locally. The input identifies `area_id`, `land_class` (`vacant_residential_resale`), `boundary_version`, `size_band_sq_yd`, `unit` (`inr_per_sq_yd`) and `statistic` (`median_unit_consideration`). Record the source URL, version, first confirmed availability date (`known_on`) and permissions for storage, analysis and public display. Each quarterly entry carries `quarter` and `status`. An observed quarter needs a positive count and median, with optional 25th and 75th percentiles. Use `verified_zero` with count zero for an explicitly complete empty cell. Leave values blank for `partial`, `suppressed` and `missing`. Citation-only inputs stay outside eligibility counts. A valid aggregate supports village and size-band analysis. [Synthetic intake cases](../tests/test_phase4.py)

## Map and verification

The Yapral evidence endpoint serves the audit decision and deeds from one snapshot. The summary is also available at `GET /api/v1/areas/yapral/estimates`. It has independent current-rate and 12-month statuses with a null estimate for each. Hover or keyboard focus displays the report. Click, Enter or tap pins it. Historical auction cards show dated observations. A request failure has a retry state.

```sh
python -B -m unittest discover -s tests -p 'test_phase*.py' -v
node --test tests/test_phase4_panel.js
```

This increment delivers the initial evidence assessment and map controls. Model evaluation and publication, withdrawal of a published model and the prospective auction experiment remain later Phase 4 work packages. [Phase 4 specification](./PHASE_4_SPEC.md)
