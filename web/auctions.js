(() => {
  'use strict';

  const $ = id => document.getElementById(id);
  const labels = {
    residential:'Residential', commercial:'Commercial', agricultural:'Agricultural', industrial:'Industrial',
    'mixed-use':'Mixed-use', unclassified:'Use unclassified', scheduled:'Scheduled', amended:'Amended',
    postponed:'Postponed', withdrawn:'Withdrawn', outcome_unknown:'Outcome unknown', no_bid:'No bids reported',
    high_bid:'Highest bid reported', accepted:'Awarded', no_award:'No award', defaulted:'Payment default',
    cancelled:'Cancelled', paid:'Paid', registered:'Registered', upcoming:'Registration upcoming',
    registration_closed:'Registration closed'
  };
  const units = {sq_yd:'sq yd', acre:'acre', lot:'lot'};
  const formatted = new Intl.NumberFormat('en-IN', {style:'currency', currency:'INR', maximumFractionDigits:2});
  const inr = value => value === null || value === undefined ? 'Unavailable' : formatted.format(value);
  const e = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  function href(url, name) {
    try {
      if (new URL(url).protocol === 'https:') return '<a href="' + e(url) + '" target="_blank" rel="noopener noreferrer">' + e(name) + ' ↗</a>';
    } catch { /* Missing source links remain unavailable. */ }
    return e(name);
  }
  function stamp(value) {
    if (!value) return 'Unavailable';
    const dayOnly = value.length === 10;
    const options = {dateStyle:'medium', timeZone:'Asia/Kolkata'};
    if (!dayOnly) options.timeStyle = 'short';
    return new Intl.DateTimeFormat('en-IN', options).format(new Date(dayOnly ? value + 'T00:00:00+05:30' : value)) +
      (dayOnly ? '' : ' IST');
  }
  const fields = [
    ['budget','All-in budget (₹)'],['registration_cash','Cash by registration (₹)'],['first_cash','Total cash by first installment (₹)'],
    ['acquisition_cost','Other acquisition costs (₹)'],['carrying_cost','Total carrying costs (₹)'],['exit_price','Assumed resale proceeds (₹)'],
    ['selling_cost','Selling costs (₹)'],['holding_months','Holding period (months)'],['required_return','Required annual return (%)']
  ];
  const reasons = Object.fromEntries(fields);
  let lots = [];
  let selected;
  let sourceList;
  let listRequest;
  let map;
  let cancelGoogle;
  let mapKind = 'overview';
  let mapGroup;
  let detailVersion = 0;
  const filterForm = $('filters');
  const statusOf = lot => labels[lot.stage === 'registration_closed' ? lot.stage : lot.status];
  const places = () => [...new Map(lots.filter(lot => lot.position).map(lot => [
    lot.locality, {id:lot.locality, name:lot.locality, lat:lot.position[0], lng:lot.position[1]}
  ])).values()];
  const mapEvents = {
    onPreview(id) { $('auction-map-note').textContent = id ? id + ' · Approximate locality' : 'Pins mark approximate auction localities.'; },
    onSelect(id) {
      mapGroup = id;
      const first = lots.find(lot => lot.locality === id);
      renderList();
      if (first) select(first.id, false);
    },
    onOutside() { mapGroup = null; renderList(); map?.setActive(selected?.locality); }
  };

  function switchMap(kind) {
    cancelGoogle?.();
    cancelGoogle = null;
    map?.destroy();
    map = null;
    const points = places();
    mapKind = kind;
    const google = kind === 'google';
    $('auction-overview').hidden = google;
    $('auction-google').hidden = !google;
    $('auction-use-google').setAttribute('aria-pressed', String(google));
    $('auction-use-overview').setAttribute('aria-pressed', String(!google));
    $('auction-map-note').textContent = points.length ? 'Pins mark approximate auction localities.' : 'No mapped lots match these filters.';
    if (google) {
      const key = document.querySelector('meta[name="google-maps-api-key"]').content.trim();
      if (!key) {
        switchMap('overview');
        $('auction-map-note').textContent = 'Set a Google Maps browser key on the local server to enable this view.';
        return;
      }
      cancelGoogle = window.startLandGoogleMap({element:$('auction-google'),localities:points,key,...mapEvents,
        onReady(controller) { map = controller; map.setActive(selected?.locality); },
        onFailure() { switchMap('overview'); $('auction-map-note').textContent = 'Google Maps is unavailable. The overview still shows the filtered lots.'; }
      });
      return;
    }
    map = window.startLandOverviewMap({element:$('auction-overview'),localities:points,...mapEvents});
    map.setActive(selected?.locality);
  }

  function renderList() {
    const visible = mapGroup ? lots.filter(lot => lot.locality === mapGroup) : lots;
    $('auction-count').textContent = visible.length + (visible.length === 1 ? ' lot' : ' lots') + (mapGroup ? ' · ' + mapGroup : '');
    $('auction-list').innerHTML = (mapGroup ? '<button id="clear-map-group" class="auction-secondary" type="button">Show all filtered lots</button>' : '') +
      (visible.map(lot => '<button class="auction-lot" type="button" data-id="' + e(lot.id) + '" aria-pressed="' + (selected?.id === lot.id) +
        '"><span><strong>' + e(lot.locality + ' · ' + lot.title) + '</strong><small>' + e(stamp(lot.start) + ' · ' + statusOf(lot)) +
        '</small></span><span>' + e(inr(lot.reserve_total)) + '<small>' + e(labels[lot.land_class]) + '</small></span></button>').join('') ||
        '<p class="auction-map-note">No lots match these filters. Try all calendar statuses for historical evidence.</p>');
  }

  function facts(items) {
    return '<dl class="auction-facts">' + items.map(([label, value]) => '<div><dt>' + e(label) + '</dt><dd>' + e(value) + '</dd></div>').join('') + '</dl>';
  }

  function renderLot(lot) {
    const terms = lot.terms;
    const basis = units[terms.basis];
    const perUnit = value => value === undefined || value === null ? 'Unavailable' : inr(value) + (basis ? ' / ' + basis : '');
    const summary = [
      ['Scheduled auction',stamp(lot.start)], ['Registration and EMD',stamp(lot.deadline)],
      ['Area',lot.area ? lot.area + ' ' + units[lot.area_unit] : 'Unavailable'],
      ['Interest on offer',lot.tenure],['Reserve',perUnit(terms.reserve)],['Reserve total',inr(lot.reserve_total)],
      ['Bid increment',perUnit(terms.step)],['Earnest money deposit',inr(terms.deposit)],
      ['Registration fee',inr(terms.registration_fee)],['Source checked',stamp(lot.checked)]
    ];
    if (lot.reported_bid) summary.push(['Reported highest bid',inr(lot.reported_bid.rate) + ' / ' + units[lot.reported_bid.basis]]);
    const canCalculate = lot.stage === 'upcoming' && lot.reserve_total !== null && lot.step_total !== null && terms.deposit_treatment === 'final_credit';
    const sameRelease = lots.filter(entry => entry.campaign === lot.campaign).length;
    const coverageNote = lot.advertised_count ? '<p class="note">Issuer advertised ' + lot.advertised_count + ' lots in this release. ' +
      sameRelease + ' from this release match your current filters.</p>' : '';
    $('auction-detail').innerHTML = '<p class="eyebrow">' + e(lot.issuer + ' · ' + labels[lot.land_class] + ' · ' + statusOf(lot)) + '</p><h2 tabindex="-1" id="lot-heading">' +
      e(lot.title) + '</h2><p>' + e(lot.locality) + '</p>' + facts(summary) + '<p>' + e(lot.notes) + '</p>' + coverageNote +
      (lot.source_stale ? '<p class="note">The source was reviewed more than a day ago. Check for updates at the issuer.</p>' : '') +
      '<p>' + href(lot.source,'Original source') + (lot.latest_source ? ' · ' + href(lot.latest_source,'Latest status source') : '') +
      (lot.participation && lot.stage === 'upcoming' ? ' · ' + href(lot.participation,'Issuer bidding portal') : '') + '</p>' +
      (lot.reoffered_from ? '<p><button id="prior-attempt" class="auction-secondary" type="button">View earlier offer</button></p>' : '') +
      '<details><summary>Notice and outcome history</summary><ul>' + lot.history.map(item => '<li>' + e(stamp(item.date) + ' · ' + labels[item.status]) +
        ' · ' + href(item.source,item.label) + '</li>').join('') + '</ul></details>' +
      (canCalculate ? '<details open><summary>Cash bid worksheet</summary><p class="note">Enter your own exit price and costs. The model reserves those costs by the final payment. ' +
        'Installment days are planning offsets from registration. Confirm the offer-letter dates before bidding.</p><form id="worksheet"><div class="bid-fields">' +
        fields.map(([key,label]) => '<label>' + e(label) + '<input type="number" min="' + (key === 'holding_months' ? 1 : 0) + '" step="' +
          (key === 'holding_months' ? 1 : '0.01') + '" name="' + key + '" required></label>').join('') +
        '</div><button class="primary">Calculate bid ceiling</button></form><div class="bid-answer" id="bid-answer" role="status"></div></details>' :
        '<p class="note">A worksheet is available for upcoming lots with complete reviewed cash-payment terms.</p>');
    $('prior-attempt')?.addEventListener('click', () => select(lot.reoffered_from));
    $('worksheet')?.addEventListener('submit', async event => {
      event.preventDefault();
      const answer = $('bid-answer');
      const button = event.target.querySelector('button');
      button.disabled = true;
      try {
        const payload = Object.fromEntries(new FormData(event.target));
        payload.terms_version = lot.version;
        const response = await fetch('/api/v1/auctions/' + encodeURIComponent(lot.id) + '/bid-ceiling', {
          method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error);
        if (result.status === 'insufficient_evidence') answer.textContent = 'Missing: ' + result.missing.join(', ');
        else if (result.status === 'below_reserve') {
          answer.textContent = 'No permitted bid fits. Binding constraint: ' + reasons[result.constraint] + '. Due upfront: ' + inr(result.upfront) + '.';
        } else {
          answer.innerHTML = '<strong>Highest permitted bid under your assumptions: ' + e(inr(result.bid_total)) + '</strong>' +
            facts([['Bid rate',inr(result.bid_rate) + ' / ' + units[result.basis]],['Next bid',inr(result.next_bid_total)],
              ['Due upfront',inr(result.upfront)],['First installment · day '+ result.first_day,inr(result.first_payment)],
              ['Final payment · day '+ result.final_day,inr(result.final_payment)],['EMD credited at final payment',inr(result.deposit)],
              ['Other acquisition and carrying costs',inr(result.other_costs)],['All-in cash',inr(result.all_in)],['Net assumed exit',inr(result.net_exit)],
              ['Binding constraint',reasons[result.constraint] || 'Unavailable']]);
        }
      } catch (error) {
        answer.textContent = error.message || 'The worksheet is temporarily unavailable.';
      } finally { button.disabled = false; }
    });
  }

  async function get(path, signal) {
    const response = await fetch(path, {signal});
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Auction evidence is unavailable.');
    return payload;
  }
  async function select(id, explicit = true, refresh = false) {
    if (id === selected?.id && !refresh) {
      if (explicit) lot-heading?.focus();
      return;
    }
    const version = ++detailVersion;
    try {
      const lot = await get('/api/v1/auctions/' + encodeURIComponent(id));
      if (version !== detailVersion) return;
      selected = lot;
      renderList();
      renderLot(lot);
      map?.setActive(lot.locality);
      if (explicit) $('lot-heading')?.focus();
    } catch (error) {
      if (version === detailVersion) $('auction-detail').textContent = error.message;
    }
  }

  async function update() {
    listRequest?.abort();
    listRequest = new AbortController();
    const request = listRequest;
    ++detailVersion;
    const params = new URLSearchParams(new FormData(filterForm));
    $('auction-count').textContent = 'Loading lots…';
    try {
      const data = await get('/api/v1/auctions?' + params, request.signal);
      if (request.signal.aborted) return;
      lots = data.lots;
      mapGroup = null;
      if (!lots.some(lot => lot.id === selected?.id)) selected = null;
      if (!sourceList) {
        sourceList = data.sources;
        for (const [name,values] of Object.entries(data.filters)) {
          const field = filterForm.elements.namedItem(name);
          if (!field) continue;
          for (const value of values) field.add(new Option(labels[value] || value,value));
        }
        $('auction-sources').innerHTML = '<ul>' + sourceList.map(source => '<li>' + href(source.url,source.name) + ' · ' +
          e(source.scope + ' Reviewed ' + stamp(source.checked) + '.') + '</li>').join('') + '</ul>';
      }
      renderList();
      switchMap(mapKind);
      if (selected || lots.length) select(selected?.id || lots[0].id, false, true);
      else $('auction-detail').textContent = 'Select a lot to see its source and bid terms.';
    } catch (error) {
      if (error.name !== 'AbortError') $('auction-count').textContent = error.message;
    }
  }

  filterForm.addEventListener('submit', event => { event.preventDefault(); update(); });
  filterForm.addEventListener('reset', () => setTimeout(update));
  $('auction-list').addEventListener('click', event => {
    const button = event.target.closest('button');
    if (button?.dataset.id) select(button.dataset.id);
    if (button?.id === 'clear-map-group') { mapGroup = null; renderList(); }
  });
  $('auction-use-overview').addEventListener('click', () => switchMap('overview'));
  $('auction-use-google').addEventListener('click', () => switchMap('google'));
  update();
})();
