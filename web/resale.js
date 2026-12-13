(() => {
  'use strict';

  const area = {
    id: 'yapral', name: 'Yapral', areaLabel: 'Alwal mandal · Medchal–Malkajgiri',
    lat: 17.50305, lng: 78.5408
  };
  const kinds = {
    sale_deed: 'Registered sale', sale_agreement: 'Agreement with possession',
    family_gift: 'Family gift', development_agreement: 'Development agreement'
  };
  const units = {sq_yd: 'sq yd', sq_ft: 'sq ft', acre: 'acres'};
  const titles = {current_rate: 'Current registered rate', resale_12m: '12-month resale trend'};

  async function fetchEvidence(signal) {
    const response = await fetch('/api/v1/areas/yapral/evidence', {signal, cache: 'no-store'});
    if (!response.ok) throw new Error('Yapral evidence is unavailable');
    const snapshot = await response.json();
    const audit = snapshot.audit;
    if (snapshot.area?.id !== area.id || audit?.area?.id !== area.id || !snapshot.snapshot_id ||
        audit.snapshot_id !== snapshot.snapshot_id || !Array.isArray(snapshot.observations) ||
        !Array.isArray(audit.summary?.candidate_observation_ids) || !Array.isArray(audit.summary?.observed_quarters) ||
        !audit.coverage?.length || !audit.current_rate?.message || !audit.resale_12m?.message) {
      throw new Error('Incomplete Yapral snapshot');
    }
    return snapshot;
  }

  const displayNumber = value => Number(value).toLocaleString('en-IN', {maximumFractionDigits: 4});
  const signedPercent = value => new Intl.NumberFormat('en-IN', {
    style: 'percent', signDisplay: 'exceptZero', maximumFractionDigits: 2
  }).format(Number(value) / 100);

  function renderTargets(audit, {escape, money, formatDate, link}) {
    const validation = [];
    const cards = Object.entries(titles).map(([key, title]) => {
      const target = audit[key];
      if (target.status !== 'published' || !target.estimate) {
        return '<div><span>' + title + '</span><strong>' + escape(target.message) + '</strong></div>';
      }
      const {estimate, evaluation} = target;
      const details = estimate.target_quarter
        ? signedPercent(estimate.change_pct) + ' · ' + escape(estimate.origin_quarter) + ' to ' + escape(estimate.target_quarter)
        : 'As of ' + formatDate(target.as_of);
      const sources = target.sources.map(source => '<li>' + link(source.url, source.locator) + '</li>').join('');
      validation.push('<details class="resale-coverage"><summary>' + title + ' validation</summary>' +
        '<p class="note">Vacant residential reference plot · ' + target.size_band_sq_yd.map(displayNumber).join('–') +
        ' sq yd. ' + escape(target.comparable_count) + ' comparable plots. Latest sale ' + formatDate(target.latest_comparable_date) + '.</p>' +
        '<p class="note">Median percentage error ' + displayNumber(evaluation.mdape_pct) + '% · ' +
        displayNumber(evaluation.baseline_mdape_pct) + '% for ' + escape(evaluation.baseline) +
        '. Median absolute error ' + money(evaluation.median_absolute_error_inr) + '/sq yd.</p>' +
        '<p class="note">' + displayNumber(evaluation.interval_coverage_pct) + '% interval coverage across ' +
        escape(evaluation.scored_count) + ' held-out observations from ' + formatDate(evaluation.test_start) + ' to ' +
        formatDate(evaluation.test_end) + '.</p>' +
        '<div class="resale-validation-links">' + link(evaluation.report_url, 'Evaluation report') +
        link(evaluation.prospective_report_url, 'Prospective review') + '</div>' +
        '<ul class="resale-validation-links">' + sources + '</ul></details>');
      return '<div class="published-estimate"><span>' + title + '</span>' +
        '<strong>' + money(estimate.point) + '<small>/sq yd</small></strong>' +
        '<p>' + details + '</p><p>' + escape(estimate.interval_pct) + '% range ' +
        money(estimate.lower) + '–' + money(estimate.upper) + '</p></div>';
    });
    return '<div class="resale-status">' + cards.join('') + '</div>' + validation.join('');
  }

  function render(snapshot, format) {
    const {escape, money, formatDate, link} = format;
    function card(row) {
      const price = row.price_kind === 'sale_deed' && row.consideration_inr
        ? '<dl class="resale-facts"><div><dt>Declared consideration</dt><dd>' + money(row.consideration_inr) + '</dd></div>' +
          '<div><dt>Stamp valuation</dt><dd>' + (row.stamp_value_inr ? money(row.stamp_value_inr) : 'Unavailable') + '</dd></div>' +
          '<div><dt>Extent</dt><dd>' + (row.area ? displayNumber(row.area) + ' ' + units[row.area_unit] : 'Unavailable') + '</dd></div>' +
          '<div><dt>Declared rate</dt><dd>' + (row.rate_inr_per_sq_yd ? money(row.rate_inr_per_sq_yd) + '/sq yd' : 'Unavailable') + '</dd></div></dl>'
        : '';
      const vacancy = row.vacancy === 'vacant' ? ' · Confirmed vacant' : '';
      return '<article class="resale-sale"><p class="resale-sale-date">' + kinds[row.price_kind] + ' · ' + formatDate(row.registered_date) +
        vacancy + '</p><h3>' + escape(row.plot) + '</h3>' + price + '<p class="note">' + escape(row.note) +
        '</p><p class="resale-source">' + link(row.source_url, 'Registration extract · ' + row.source_locator) +
        '</p></article>';
    }
    const {summary, coverage} = snapshot.audit;
    const candidateIds = new Set(summary.candidate_observation_ids);
    const candidates = snapshot.observations.filter(row => candidateIds.has(row.id));
    const supporting = snapshot.observations.filter(row => !candidateIds.has(row.id));
    const quarterLabels = {
      complete: 'Complete extract reviewed', verified_no_candidates: 'Complete extract, no reviewed candidates',
      partial_sample: 'Partial evidence', unknown: 'Coverage unknown'
    };
    const rows = coverage.slice().reverse().map(item =>
      '<tr><th scope="row">' + escape(item.quarter.replace('-', ' ')) + '</th><td>' +
      (item.state === 'unknown' ? '—' : escape(item.candidate_count)) + '</td><td>' +
      escape(quarterLabels[item.state]) + '</td></tr>'
    ).join('');
    const latest = summary.latest_candidate_date ? formatDate(summary.latest_candidate_date) : 'Unavailable';
    const vacancy = summary.unverified_vacancy > 0
      ? 'Vacancy is unverified for ' + escape(summary.unverified_vacancy) + ' of ' + escape(summary.candidate_histories) + ' candidate histories.'
      : 'Vacancy is confirmed for ' + escape(summary.confirmed_vacant_candidates) + ' candidate histories.';
    return '<p class="resale-class">Vacant residential plot resale</p>' +
      '<div id="resale-estimates">' + renderTargets(snapshot.audit, format) + '</div>' +
      '<dl class="resale-summary"><div><dt>Candidate histories</dt><dd>' + escape(summary.candidate_histories) + '</dd></div>' +
      '<div><dt>Observed quarters</dt><dd>' + summary.observed_quarters.length + ' of ' + escape(summary.reviewed_quarters) + '</dd></div>' +
      '<div><dt>Latest candidate sale</dt><dd>' + escape(latest) + '</dd></div></dl>' +
      '<p class="note">' + vacancy + '</p>' +
      '<details class="resale-coverage"><summary>Quarterly coverage</summary>' +
      '<p class="note">Counts show the latest candidate in the review window for each plot or transferred portion. ' +
      'A dash marks an unknown quarter. A complete extract may contain earlier candidate deeds counted under a later quarter.</p>' +
      '<div class="resale-table" tabindex="0" aria-label="Quarterly Yapral coverage">' +
      '<table><thead><tr><th scope="col">Quarter</th><th scope="col">Histories</th><th scope="col">Evidence</th></tr></thead><tbody>' +
      rows + '</tbody></table></div></details><div class="section-line"><h3>Candidate resales</h3></div>' +
      (candidates.length
        ? '<div class="resale-sales" role="region" tabindex="0" aria-label="Candidate resale sources">' + candidates.map(card).join('') + '</div>'
        : '<p class="note">No candidate deeds in the review window.</p>') +
      '<details class="resale-coverage"><summary>Other reviewed records <span>' +
      supporting.length + '</span></summary>' + supporting.map(card).join('') + '</details>' +
      '<p class="note">' + link(snapshot.area.locationSource, 'Approximate locality point source') + '</p>';
  }

  window.yapralResale = {area, fetchEvidence, render, renderTargets};
})();
