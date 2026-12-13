(() => {
  'use strict';

  const fallbackArea = {
    id: 'yapral', name: 'Yapral', areaLabel: 'Alwal mandal · Medchal–Malkajgiri',
    lat: 17.50305, lng: 78.5408, precision: 'Approximate locality point'
  };
  const kinds = {
    sale_deed: 'Registered sale', sale_agreement: 'Agreement with possession',
    family_gift: 'Family gift', development_agreement: 'Development agreement'
  };
  const units = {sq_yd: 'sq yd', sq_ft: 'sq ft', acre: 'acres'};
  const titles = {current_rate: 'Current registered rate', resale_12m: '12-month resale trend'};

  async function fetchEvidence(areaId, signal) {
    const response = await fetch('/api/v1/areas/' + encodeURIComponent(areaId) + '/evidence', {signal, cache: 'no-store'});
    if (!response.ok) throw new Error('Resale evidence is unavailable');
    const snapshot = await response.json();
    const audit = snapshot.audit;
    if (snapshot.area?.id !== areaId || audit?.area?.id !== areaId || !snapshot.snapshot_id ||
        audit.snapshot_id !== snapshot.snapshot_id || !Array.isArray(snapshot.observations) ||
        !Array.isArray(audit.summary?.candidate_observation_ids) || !Array.isArray(audit.summary?.observed_quarters) ||
        !audit.coverage?.length || !audit.current_rate?.message || !audit.resale_12m?.message) {
      throw new Error('Incomplete or mismatched resale snapshot');
    }
    return snapshot;
  }

  async function fetchCoverage(signal) {
    const response = await fetch('/api/v1/areas', {signal, cache: 'no-store'});
    if (!response.ok) throw new Error('Resale coverage is unavailable');
    return response.json();
  }

  async function locate({lat, lng}, signal) {
    const query = new URLSearchParams({lat, lng});
    const response = await fetch('/api/v1/areas/locate?' + query, {signal, cache: 'no-store'});
    if (!response.ok) throw new Error('Area lookup is unavailable');
    return response.json();
  }

  const normalized = value => value.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '')
    .replace(/[^\p{L}\p{N}]+/gu, ' ').trim();

  function search(places, value) {
    const query = normalized(value);
    const matches = places.filter(place => {
      const text = normalized([place.name, place.areaLabel, ...(place.aliases ?? [])].join(' '));
      return query.split(' ').every(word => text.includes(word));
    });
    const ambiguous = matches.find(place => place.ambiguous_aliases?.some(alias => normalized(alias) === query));
    return {matches, ambiguity: ambiguous?.ambiguity_note};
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
      '<div class="resale-table" tabindex="0" aria-label="' + escape('Quarterly ' + snapshot.area.name + ' coverage') + '">' +
      '<table><thead><tr><th scope="col">Quarter</th><th scope="col">Histories</th><th scope="col">Evidence</th></tr></thead><tbody>' +
      rows + '</tbody></table></div></details><div class="section-line"><h3>Candidate resales</h3></div>' +
      (candidates.length
        ? '<div class="resale-sales" role="region" tabindex="0" aria-label="Candidate resale sources">' + candidates.map(card).join('') + '</div>'
        : '<p class="note">No candidate deeds in the review window.</p>') +
      '<details class="resale-coverage"><summary>Other reviewed records <span>' +
      supporting.length + '</span></summary>' + supporting.map(card).join('') + '</details>' +
      '<p class="note resale-location-links">' + link(snapshot.area.locationSource,
        snapshot.area.boundary_version ? 'Reviewed boundary source' : 'Approximate locality point source') +
      (snapshot.area.scope_source && snapshot.area.scope_source !== snapshot.area.locationSource
        ? ' ' + link(snapshot.area.scope_source, 'Evidence geography source') : '') + '</p>';
  }

  function renderCoverage(report, {escape, formatDate}) {
    const rows = report.areas.map(item => {
      const {area, targets, first_quarter: first, last_quarter: last, observed_quarters: observed} = item;
      const period = first ? escape(first.replace('-', ' ') + ' to ' + last.replace('-', ' ')) : '';
      const quarters = observed
        ? observed.length + ' observed · ' + item.unknown_quarters.length + ' unknown<small>' + period + '</small>'
        : 'Unavailable';
      const latest = item.latest_candidate_date ? formatDate(item.latest_candidate_date) : '—';
      const cells = targets.map(target => '<td>' + escape(target.status === 'published' ? 'Published' : target.message) + '</td>');
      return '<tr><th scope="row"><button type="button" data-id="' + escape(area.id) + '">' + escape(area.name) +
        '</button><small>' + escape(area.precision) + '</small></th><td>' +
        escape(item.candidate_histories ?? '—') + '</td><td>' + quarters + '</td><td>' + latest + '</td>' +
        cells.join('') + '</tr>';
    }).join('');
    return '<p class="coverage-note">Vacant residential resale study · Evidence as of ' + formatDate(report.as_of) +
      '. Sales totals are unavailable for unknown quarters.</p><div class="resale-table coverage-table" tabindex="0" aria-label="Resale coverage by area">' +
      '<table><thead><tr><th scope="col">Area</th><th scope="col">Candidate histories</th>' +
      '<th scope="col">Quarterly coverage</th><th scope="col">Latest candidate sale</th>' +
      '<th scope="col">Current rate</th><th scope="col">12-month trend</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
  }

  window.resalePanel = {fallbackArea, fetchEvidence, fetchCoverage, locate, search, render, renderTargets, renderCoverage};
})();
