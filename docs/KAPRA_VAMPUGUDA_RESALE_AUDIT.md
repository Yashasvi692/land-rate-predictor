# Kapra/Vampuguda resale audit · Phase 4

**Decision on 13 December 2026.** The reviewed evidence supports two dated open-plot resale references from one developer acquisition group. The latest date is 22 October 2021. Withhold the current registered rate and the 12-month trend. The audit covers the Vampuguda locality within Kapra, where the deeds can be matched by survey and plot. It provides no ward-wide or mandal-wide price estimate.

## Locality and coverage

The district lists Kapra as a village within Kapra mandal. The registration extract for Survey 650 calls the location Khapra (M), Vampuguda Colony. The two deeds also use Vampuguda or Vampuguda Village, Kapra. Keep the Vampuguda locality attached to the matched survey and plots when comparing records. A Kapra SRO hit alone can cover other villages. [District village list](https://medchal-malkajgiri.telangana.gov.in/village-panchayats/) · [Vampuguda registration extract, page 17](https://img.staticmb.com/mbimages/reradoc/2024/09/02/5212763Copyofthelegaltitlereport3_2_3.pdf#page=17)

| Check | Yapral | Kapra/Vampuguda |
|---|---:|---:|
| Reviewed records | 12 | 6 |
| Latest candidate sale per plot or transferred portion | 4 | 2 |
| Candidates described as vacant at sale | 0 | 2 |
| Candidate quarters in 2018 Q1–2026 Q3 | 3 of 35 | 1 of 35 |
| Latest candidate sale | 12 May 2022 | 22 October 2021 |
| Candidate quarter pairs four quarters apart | 0 | 0 |
| Current rate and 12-month trend | Withheld | Withheld |

In the Vampuguda sample, both selected candidates fall in 2021 Q4. Earlier deeds remain in the title history. The remaining 34 quarters lack a verified complete extract. No quarter has been classified as having zero resales village-wide. [Yapral comparison](./YAPRAL_PHASE_4_AUDIT.md) · [Kapra/Vampuguda reviewed records](../data/kapra-vampuguda-sales.csv)

## Reviewed sales and exclusions

| Record | Observed amount and treatment |
|---|---|
| Survey 650, plot 1 · Kapra deed 6656/2021 | 22 October 2021, 202 sq yd, ₹10,61,000 declared consideration (₹5,252.48/sq yd). The recorded stamp valuation was ₹10,60,500. The deed says the plot was vacant. [Deed declaration](https://img.staticmb.com/mbimages/reradoc/2024/09/02/5212763Copyofthelegaltitlereport3_2_3.pdf#page=9) · [Registry extract](https://img.staticmb.com/mbimages/reradoc/2024/09/02/5212763Copyofthelegaltitlereport3_2_3.pdf#page=17) |
| Survey 650, plot 2 · Kapra deed 6654/2021 | 22 October 2021, 203 sq yd, ₹10,66,000 declared consideration (₹5,251.23/sq yd). The recorded stamp valuation was ₹10,65,750. The deed says the plot was vacant. [Deed declaration](https://img.staticmb.com/mbimages/reradoc/2024/09/02/5212763Copyofthelegaltitlereport_2_1.pdf#page=9) · [Registration endorsement](https://img.staticmb.com/mbimages/reradoc/2024/09/02/5212763Copyofthelegaltitlereport_2_1.pdf#page=2) |
| Previous title events | Plot 1 sold for ₹10 lakh on 3 July 2021 and references a 2002 agreement with power of attorney. Plot 2’s title cites a 2006 conveyance, whose price remains unverified. The July 2021 sale stays in history because the October sale is the latest candidate for the same plot. [Plot 1 history](https://img.staticmb.com/mbimages/reradoc/2024/09/02/5212763Copyofthelegaltitlereport3_2_3.pdf#page=17) · [Plot 2 title recital](https://img.staticmb.com/mbimages/reradoc/2024/09/02/5212763Copyofthelegaltitlereport_2_1.pdf#page=3) |
| Survey 60 · Kapra deed 5179/2021 | The 9 August 2021 sale covered 3,000 sq yd assembled from two parts of a former house property, for ₹1.575 crore. Its asset history and combined extent put it outside the single-plot sample. [Deed and schedule](https://img.staticmb.com/mbimages/reradoc/2024/09/02/5212763Copyofthelegaltitlereport2_2_2.pdf#page=5) |

The two October deeds name the same developer as buyer, cover adjoining plots and exceed their respective stamp valuations by ₹500 and ₹250 in total. Count them as **two parcel histories and one acquisition group** when assessing independence. The records establish what was declared in the deeds. They leave open whether either price reflects an arm’s-length transaction available to a typical buyer. The sample provides zero established independent market comparables, and permission for model reuse remains unverified.

## Public data checked

- **Telangana Open Data.** The December 2024 extent-wise file contains 289 records for Kapra SRO 1526, including 104 rows labeled Open Plots. These rows group registration counts and revenue by office, date, extent and unit. The columns lack village, deed or parcel identity and sale consideration. Keep the file as registration-activity evidence. [Government catalog](https://data.telangana.gov.in/data.json) · [December 2024 extent dataset](https://data.telangana.gov.in/sites/default/files/uploaded_resources/sro-wise-property-stats_2024_12.csv)
- **Registry and TG RERA records.** The matching RERA title filings offer selective evidence. A separate Tirumala Shivpuri Colony project near Vampuguda cites a 2018 sale covering multiple plots or portions. The reviewed agreement excerpt supplies no comparable plot consideration. Other public results include apartment project filings and asking prices. The source review found no reusable extract or quarterly consideration series for privately resold vacant residential plots in Vampuguda. [TG RERA project search](https://rerait.telangana.gov.in/searchlist/search) · [Adjacent project filing](https://img.staticmb.com/mbimages/reradoc/2024/09/03/5253041Proformaoftheallotmentletterandagreementforsale_2_4.pdf#page=2)

## Reproduce the audit

```sh
python -B resale_audit.py --area kapra-vampuguda --as-of 2026-12-13
```

This runs the Yapral audit logic against a separate reviewed CSV and returns the snapshot ID, deed counts, 35 quarterly rows and both estimates as null. The two same-day deeds count separately in the candidate history field. The acquisition-group review above explains their dependence. A future batch needs reusable declared sale consideration and independent vacant-plot comparables across recent periods. [Reviewed data](../data/kapra-vampuguda-sales.csv) · [Phase 4 criteria](./PHASE_4_SPEC.md)
