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

  async function fetchEvidence() {
    const response = await fetch('/api/v1/areas/yapral/evidence');
    if (!response.ok) throw new Error('Yapral evidence is unavailable');
    const snapshot = await response.json();
    if (snapshot.area?.id !== area.id || !Array.isArray(snapshot.observations) || !snapshot.coverage?.length) {
      throw new Error('Incomplete Yapral snapshot');
    }
    return snapshot;
  }

  function render(snapshot, {escape, money, formatDate, link}) {
    const displayNumber = value => Number(value).toLocaleString('en-IN', {maximumFractionDigits: 4});
    function card(row) {
      const price = row.price_kind === 'sale_deed' && row.consideration_inr
        ? '<dl class="resale-facts"><div><dt>Declared consideration</dt><dd>' + money(row.consideration_inr) + '</dd></div>' +
          '<div><dt>Stamp valuation</dt><dd>' + (row.stamp_value_inr ? money(row.stamp_value_inr) : 'Unavailable') + '</dd></div>' +
          '<div><dt>Extent</dt><dd>' + (row.area ? displayNumber(row.area) + ' ' + units[row.area_unit] : 'Unavailable') + '</dd></div>' +
          '<div><dt>Declared rate</dt><dd>' + (row.rate_inr_per_sq_yd ? money(row.rate_inr_per_sq_yd) + '/sq yd' : 'Unavailable') + '</dd></div></dl>'
        : '';
      return '<article class="resale-sale"><p class="resale-sale-date">' + kinds[row.price_kind] + ' · ' + formatDate(row.registered_date) +
        '</p><h3>' + escape(row.plot) + '</h3>' + price + '<p class="note">' + escape(row.note) +
        (row.vacancy === 'unverified' && row.price_kind === 'sale_deed' ? ' Vacant condition is unverified.' : '') +
        '</p><p class="resale-source">' + link(row.source_url, 'Registration extract · ' + row.source_locator) +
        '</p></article>';
    }
    const candidates = snapshot.observations.filter(row => row.review_state === 'candidate');
    const supporting = snapshot.observations.filter(row => row.review_state !== 'candidate');
    const coverage = snapshot.coverage.slice().reverse().map(item => {
      const description = item.extract_status === 'complete' ? 'Complete extract reviewed' :
        item.candidate_count ? 'Partial evidence' : 'Coverage unknown';
      return '<tr><th scope="row">' + escape(item.quarter.replace('-', ' ')) + '</th><td>' +
        item.candidate_count + '</td><td>' + description + '</td></tr>';
    }).join('');
    return '<div class="resale-status"><div><span>Current registered rate</span><strong>Insufficient evidence</strong></div>' +
      '<div><span>12-month resale forecast</span><strong>Insufficient history</strong></div></div>' +
      '<details class="resale-coverage"><summary>Quarterly coverage <span>' +
      snapshot.observed_quarters + ' of ' + snapshot.coverage.length + ' quarters</span></summary>' +
      '<p class="note">Counts use the latest candidate in the review window for each plot or transferred portion. These are documented examples. ' +
      'Unknown coverage means there is no verified complete extract.</p><div class="resale-table" tabindex="0" aria-label="Quarterly Yapral coverage">' +
      '<table><thead><tr><th scope="col">Quarter</th><th scope="col">Candidates</th><th scope="col">Evidence</th></tr></thead><tbody>' +
      coverage + '</tbody></table></div></details><div class="section-line"><h3>Candidate resales</h3><span class="units">' +
      candidates.length + '</span></div>' + (candidates.map(card).join('') || '<p class="note">No candidates in this snapshot.</p>') +
      '<details class="resale-coverage"><summary>Earlier deeds and excluded records <span>' +
      supporting.length + '</span></summary>' + supporting.map(card).join('') + '</details>' +
      '<p class="note">' + link(snapshot.area.locationSource, 'Approximate locality point source') + '</p>';
  }

  window.yapralResale = {area, fetchEvidence, render};
})();
