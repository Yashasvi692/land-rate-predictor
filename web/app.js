(() => {
  'use strict';

  const $ = id => document.getElementById(id);
  const pilot = window.yapralResale;
  const localities = [pilot.area, ...window.landLocalities];
  const byId = new Map(localities.map(place => [place.id, place]));
  const money = value => '₹' + Math.round(value).toLocaleString('en-IN');
  const asDate = value => new Date(value + 'T00:00:00Z');
  const formatDate = (value, options = {day:'numeric',month:'short',year:'numeric'}) =>
    new Intl.DateTimeFormat('en-GB', {...options,timeZone:'UTC'}).format(value instanceof Date ? value : asDate(value));
  const latest = place => place.observations?.at(-1);
  const escape = value => String(value).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const link = (url, title) => '<a href="' + escape(url) + '" target="_blank" rel="noopener noreferrer">' + escape(title) + ' ↗</a>';
  const icons = {
    pin:'<path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>',
    layers:'<path d="m3 7 9-5 9 5-9 5-9-5Zm0 5 9 5 9-5M3 17l9 5 9-5"/>',
    calendar:'<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 11h18"/>',
    search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
    plus:'<path d="M12 5v14M5 12h14"/>',minus:'<path d="M5 12h14"/>',
    fit:'<path d="M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5"/>',
    cursor:'<path d="m5 3 14 10-7 1-3 7-4-18Z"/>',
    book:'<path d="M3 5q5-2 9 1 3-3 9-1v14q-5-2-9 1-3-3-9-1Zm9 1v14"/>',
    close:'<path d="m6 6 12 12M18 6 6 18"/>',
    map:'<path d="m2 5 6-3 8 3 6-3v17l-6 3-8-3-6 3V5Zm6-3v17m8-14v17"/>',
    tack:'<path d="m14 3 7 7-2 1-2-1-4 4v3l-2 1-5-5 1-2h3l4-4-1-2 1-2ZM3 21l6-6"/>',
    locate:'<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3"/>',
    plot:'<path d="m3 15 7-11 11 3-5 13-13-5Z"/><path d="m5 15 9-4 4-4"/>'
  };
  function hydrateIcons(root = document) {
    root.querySelectorAll('[data-icon]:empty').forEach(el => {
      el.setAttribute('aria-hidden','true');
      el.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + icons[el.dataset.icon] + '</svg>';
    });
  }

  let active = pilot.area.id;
  let pilotSnapshot;
  let pilotLoading = false;
  let pilotFailed = false;
  let pinned = null;
  let tab = 'trend';
  const scenarios = new Map();
  let controller;
  let cancelGoogle;
  let provider = 'overview';
  let attemptedKey = '';
  let googleFailed = false;
  const savedKey = 'parcel-atlas.maps.key';
  function sessionGet(key) { try { return sessionStorage.getItem(key); } catch { return null; } }
  function sessionSet(key,value) { try { sessionStorage.setItem(key,value); } catch { /* Storage can be disabled on file URLs. */ } }
  const configuredKey = () => sessionGet(savedKey) || document.querySelector('meta[name="google-maps-api-key"]').content.trim();
  function showMessage(message = '') {
    $('map-message').textContent = message;
    $('map-message').hidden = !message;
  }

  function outlook(place) {
    const observations = place.observations;
    const first = observations[0];
    const last = latest(place);
    const years = (asDate(last.date) - asDate(first.date)) / (365.2425 * 86400000);
    const hasPace = observations.length >= 3 && years >= 1;
    const usePace = hasPace && (scenarios.get(place.id) ?? 'pace') === 'pace';
    const growth = usePace ? Math.pow(last.rate / first.rate, 1 / years) - 1 : 0;
    const date = asDate(last.date);
    date.setUTCFullYear(date.getUTCFullYear() + 1);
    return {hasPace,usePace,growth,rate:last.rate * (1 + growth),date};
  }

  function trendChart(place, forecast) {
    const history = place.observations.map(o => ({time:asDate(o.date).getTime(),rate:o.rate}));
    const last = history.at(-1);
    const future = {time:forecast.date.getTime(),rate:forecast.rate};
    const all = [...history,future];
    const minRate = Math.min(...all.map(d => d.rate));
    const maxRate = Math.max(...all.map(d => d.rate));
    const spread = Math.max(maxRate - minRate, maxRate * .06);
    const lo = minRate - spread * .18, hi = maxRate + spread * .18;
    const x = d => 39 + ((d.time - history[0].time) / (future.time - history[0].time)) * 265;
    const y = d => 78 - (d.rate - lo) / (hi - lo) * 66;
    const xy = d => x(d).toFixed(2) + ',' + y(d).toFixed(2);
    const grid = [0,.5,1].map(f => {
      const level = lo + (hi-lo)*f;
      const py = y({rate:level});
      return '<path d="M38 '+py+'H305" stroke="#e0e8de" stroke-dasharray="3 3"/><text x="33" y="'+(py+3)+'" text-anchor="end">'+(level/1000).toFixed(1)+'k</text>';
    }).join('');
    const points = history.map(d => '<circle cx="'+x(d)+'" cy="'+y(d)+'" r="3.1" stroke="white" stroke-width="1.2" fill="#21735a"><title>'+escape(formatDate(new Date(d.time))+' · '+money(d.rate))+'</title></circle>').join('');
    return '<svg class="chart" viewBox="0 0 315 100" preserveAspectRatio="none" role="img" aria-label="'+escape('Auction history for '+place.name+' with a one-year scenario of '+money(forecast.rate)+' per square yard')+'">' +
      '<rect x="'+x(last)+'" y="7" width="'+(305-x(last))+'" height="71" rx="2" fill="#faf5e9"/>'+grid+
      '<polyline fill="none" stroke="#21735a" stroke-width="2.2" points="'+history.map(xy).join(' ')+'"/>'+
      '<line x1="'+x(last)+'" y1="'+y(last)+'" x2="'+x(future)+'" y2="'+y(future)+'" stroke="#ab762c" stroke-width="2" stroke-dasharray="4 3"/>'+points+
      '<circle cx="'+x(future)+'" cy="'+y(future)+'" r="3.2" fill="#fff" stroke="#ab762c" stroke-width="1.6"/>'+
      '<text x="38" y="96">'+formatDate(new Date(history[0].time),{month:'short',year:'2-digit'})+'</text><text x="304" y="96" text-anchor="end">'+formatDate(forecast.date,{month:'short',year:'2-digit'})+'</text></svg>';
  }

  function renderTrend(place) {
    const result = outlook(place);
    const select = result.hasPace
      ? '<select id="scenario" aria-label="Projection scenario" class="scenario-select"><option value="pace" '+(result.usePace?'selected':'')+'>Historical pace</option><option value="flat" '+(!result.usePace?'selected':'')+'>Flat baseline</option></select>'
      : '<span class="units">Flat baseline</span>';
    const change = new Intl.NumberFormat('en-IN',{style:'percent',signDisplay:'exceptZero',maximumFractionDigits:1}).format(result.growth);
    const explanation = result.usePace ? 'Extends the '+change+' annualised change between the first and latest auctions.' :
      result.hasPace ? 'Carries the latest auction average forward with zero growth.' : 'Two auction rounds provide limited trend evidence. The baseline assumes zero growth.';
    return '<div class="section-line"><h3>12-month outlook</h3>'+select+'</div>'+trendChart(place,result)+
      '<div class="chart-key"><span><i class="line-key"></i> Auction average</span><span><i class="line-key dashed"></i> Scenario</span></div>'+
      '<div class="trend-end"><small>Scenario · '+formatDate(result.date,{month:'short',year:'numeric'})+'</small><strong>'+money(result.rate)+' <small>/ sq yd</small></strong></div>'+
      '<p class="note">'+escape(explanation)+' Unvalidated projection.</p>';
  }

  function renderEvidence(place) {
    const sales = place.observations.slice().reverse().map(o => '<div class="source-row">'+link(o.url,money(o.rate)+' / sq yd · '+formatDate(o.date))+'<small>'+escape(o.publisher+' · '+o.label)+'</small></div>');
    if (place.asking) sales.push('<div class="source-row">'+link(place.asking.url,'Listed asking rate · '+place.asking.dateLabel)+'<small>'+escape(place.asking.publisher+' · '+place.asking.label)+'</small></div>');
    const context = place.context.map(c => '<div class="source-row">'+link(c.url,c.title)+'<small>'+escape(c.publisher+' · Planning context')+'</small><p>'+escape(c.description)+'</p></div>');
    return '<div class="evidence-list" tabindex="0" aria-label="Price and planning references">'+sales.concat(context).join('')+'</div><p class="note">'+escape(place.note)+'</p>';
  }

  function renderPilotBody() {
    if (pilotSnapshot) {
      $('report-body').innerHTML = pilot.render(pilotSnapshot, {escape, money, formatDate, link});
    } else if (pilotFailed) {
      $('report-body').innerHTML = '<p class="note" role="status">Yapral evidence could not be loaded. Open the local server if you are viewing a file.</p>' +
        '<button id="retry-pilot" type="button" class="primary">Retry evidence</button>';
    } else {
      $('report-body').innerHTML = '<p class="note" role="status">Loading Yapral evidence…</p>';
    }
  }

  async function loadPilot() {
    if (pilotLoading) return;
    pilotLoading = true;
    pilotFailed = false;
    if (active === pilot.area.id) renderPilotBody();
    try {
      pilotSnapshot = await pilot.fetchEvidence();
    } catch {
      pilotFailed = true;
    } finally {
      pilotLoading = false;
      if (active === pilot.area.id) renderPilotBody();
    }
  }

  function renderReport() {
    const place = byId.get(active);
    document.querySelectorAll('.locality-item').forEach(button => {
      button.classList.toggle('active',button.dataset.id === active);
      button.setAttribute('aria-pressed',String(button.dataset.id === pinned));
    });
    controller?.setActive(active);
    if (!place) {
      $('report-head').innerHTML = '<div class="empty"><span class="dialog-icon" data-icon="locate"></span><h2>No local rate here</h2><p>Select Yapral for registered sale evidence or another marked locality for auction history.</p></div>';
      $('report-body').replaceChildren();
      hydrateIcons($('report-head'));
      return;
    }
    const isPinned = pinned === active;
    if (place.id === pilot.area.id) {
      $('report-head').innerHTML = '<div class="report-top"><span class="eyebrow"><span data-icon="locate"></span>' +
        (isPinned ? 'Pinned locality' : 'Resale pilot') + '</span><a class="back-map" href="#map-title">Back to map ↑</a>' +
        '<button type="button" class="pin-toggle" id="pin" aria-label="' + (isPinned ? 'Unpin locality' : 'Pin this locality') +
        '" aria-pressed="' + isPinned + '"><span data-icon="tack"></span></button></div>' +
        '<h2 class="locality-name">' + escape(place.name) + '</h2><p class="location-detail">' + escape(place.areaLabel) +
        ' · Approximate locality point</p>';
      renderPilotBody();
      hydrateIcons($('report-head'));
      return;
    }
    const last = latest(place);
    const referenceCount = place.observations.length + place.context.length + Number(Boolean(place.asking));
    const asking = place.asking ? '<div class="asking-row"><span>Listed asking rate · '+escape(place.asking.dateLabel)+'</span><b>'+link(place.asking.url,money(place.asking.rate))+' / sq yd</b></div>' : '';
    $('report-head').innerHTML = '<div class="report-top"><span class="eyebrow"><span data-icon="locate"></span>'+(isPinned?'Pinned locality':'Locality insight')+'</span><a class="back-map" href="#map-title">Back to map ↑</a><button type="button" class="pin-toggle" id="pin" title="'+(isPinned?'Unpin locality':'Pin this locality')+'" aria-label="'+(isPinned?'Unpin locality':'Pin this locality')+'" aria-pressed="'+isPinned+'"><span data-icon="tack"></span></button></div>'+
      '<h2 class="locality-name">'+escape(place.name)+'</h2><p class="location-detail">'+escape(place.areaLabel)+' · HMDA residential layout</p>'+
      '<div class="rate-box"><div class="rate-label">Latest auction average</div><div class="rate-number">'+money(last.rate)+'<small>/ sq yd</small></div><div class="rate-source">'+formatDate(last.date)+' · '+link(last.url,last.publisher)+'</div>'+asking+'</div>'+
      '<div class="tabs" aria-label="Locality information"><button id="show-trend" aria-pressed="'+(tab==='trend')+'">Price trend</button><button id="show-evidence" aria-pressed="'+(tab==='evidence')+'">Evidence ('+referenceCount+')</button></div>';
    $('report-body').innerHTML = tab === 'trend' ? renderTrend(place) : renderEvidence(place);
    hydrateIcons($('report-head'));
  }

  function activate(id, pin = false) {
    if (!byId.has(id)) return;
    if (pin) pinned = id;
    if (active === id && !pin) return;
    active = id;
    renderReport();
  }
  function pick(id) {
    activate(id,true);
    controller?.focus(id);
    if (window.matchMedia('(max-width:730px)').matches) document.querySelector('.report').scrollIntoView({block:'start'});
    $('search-results').hidden = true;
  }
  function clearPoint() {
    pinned = null;
    active = null;
    renderReport();
  }
  const events = {
    onPreview(id) { if (id && !pinned) activate(id); },
    onSelect(id) {
      activate(id,true);
      if (window.matchMedia('(max-width:730px)').matches) {
        document.querySelector('.report').scrollIntoView({block:'start'});
      }
    },
    onOutside:clearPoint
  };
  function providerButtons(kind) {
    $('google-toggle').setAttribute('aria-pressed',String(kind==='google'));
    $('overview-toggle').setAttribute('aria-pressed',String(kind==='overview'));
    $('google-map').hidden = kind !== 'google';
    $('overview-map').hidden = kind !== 'overview';
    $('schematic-label').hidden = kind !== 'overview';
  }
  function overview(message = '') {
    cancelGoogle?.();
    cancelGoogle = null;
    controller?.destroy?.();
    provider = 'overview';
    providerButtons(provider);
    controller = window.startLandOverviewMap({element:$('overview-map'),localities,...events});
    controller.setActive(active);
    showMessage(message);
  }
  function loadGoogle(key) {
    controller?.destroy?.();
    controller = null;
    provider = 'google';
    providerButtons(provider);
    attemptedKey = key;
    googleFailed = false;
    showMessage('Loading Google Maps…');
    cancelGoogle = window.startLandGoogleMap({element:$('google-map'),key,localities,...events,
      onReady(mapController) {
        controller = mapController;
        controller.setActive(active);
        showMessage();
      },
      onFailure(reason) {
        googleFailed = true;
        overview(reason+' Showing the overview. Open Google Maps to check your key.');
      }
    });
  }

  $('report-head').addEventListener('click',event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button.id === 'pin') pinned = pinned === active ? null : active;
    if (button.id === 'show-trend') tab = 'trend';
    if (button.id === 'show-evidence') tab = 'evidence';
    renderReport();
    $(button.id)?.focus({preventScroll:true});
  });
  $('report-body').addEventListener('click', event => {
    if (event.target.id === 'retry-pilot') loadPilot();
  });
  $('report-body').addEventListener('change',event => {
    if (event.target.id !== 'scenario') return;
    scenarios.set(active,event.target.value);
    renderReport();
    $('scenario')?.focus({preventScroll:true});
  });

  function buildCoverage() {
    $('locality-grid').innerHTML = localities.map(place => {
      const observation = latest(place);
      const summary = observation ? money(observation.rate) : 'Resale evidence';
      return '<button class="locality-item" data-id="'+escape(place.id)+'"><span class="locality-icon" data-icon="plot"></span>' +
        '<span class="locality-copy"><strong>'+escape(place.name)+'</strong><small>'+escape(place.areaLabel)+'</small></span><b>'+summary+'</b></button>';
    }).join('');
    $('coverage-count').textContent = localities.length;
    const lastDate = localities.map(place => latest(place)?.date).filter(Boolean).sort().at(-1);
    $('last-date').textContent = lastDate ? formatDate(lastDate) : '—';
    $('locality-grid').addEventListener('focusin', event => {
      const button = event.target.closest('button[data-id]');
      if (button) events.onPreview(button.dataset.id);
    });
    $('locality-grid').addEventListener('click',event => {
      const button = event.target.closest('button');
      if (button) pick(button.dataset.id);
    });
  }

  function showMatches() {
    const query = $('search').value.trim().toLowerCase();
    const matches = localities.filter(p=>p.name.toLowerCase().includes(query) || p.areaLabel.toLowerCase().includes(query));
    $('search-results').innerHTML = matches.length
      ? matches.map(p=>'<button type="button" data-id="'+escape(p.id)+'">'+escape(p.name)+'</button>').join('')
      : '<p>No covered localities match.</p>';
    $('search-results').hidden = false;
  }
  $('search').addEventListener('focus',showMatches);
  $('search').addEventListener('input',showMatches);
  $('search').addEventListener('search',showMatches);
  $('search-results').addEventListener('click',e=>{
    const match = e.target.closest('button');
    if (match) { pick(match.dataset.id); $('search').value = ''; }
  });
  document.querySelector('.search-wrap').addEventListener('keydown',e=>{
    if (e.key === 'Escape' && !$('search-results').hidden) {
      e.stopPropagation(); $('search').focus(); $('search-results').hidden = true; return;
    }
    const matches = [...$('search-results').querySelectorAll('button')];
    if (e.key === 'Enter' && e.target === $('search') && !$('search-results').hidden && matches[0]) {
      e.preventDefault(); pick(matches[0].dataset.id); $('search').value='';
    }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if ($('search-results').hidden) showMatches();
      const options = [...$('search-results').querySelectorAll('button')];
      const index = options.indexOf(document.activeElement);
      options[Math.min(options.length-1,Math.max(0,index+(e.key==='ArrowDown'?1:-1)))]?.focus();
    }
  });
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || document.querySelector('dialog[open]') || !active) return;
    if (document.querySelector('.report').contains(document.activeElement)) $('search').focus();
    $('search-results').hidden = true;
    clearPoint();
  });
  document.addEventListener('pointerdown',e=>{ if (!e.target.closest('.search-wrap')) $('search-results').hidden=true; });
  document.querySelector('.search-wrap').addEventListener('focusout',e=>{ if (!e.currentTarget.contains(e.relatedTarget)) $('search-results').hidden=true; });
  document.querySelectorAll('[data-open]').forEach(b=>b.addEventListener('click',()=>$(b.dataset.open).showModal()));
  document.querySelectorAll('[data-close]').forEach(b=>b.addEventListener('click',()=>b.closest('dialog').close()));
  document.querySelectorAll('dialog').forEach(d=>d.addEventListener('click',e=>{ if(e.target === d) d.close(); }));
  $('overview-toggle').addEventListener('click',()=>{ if(provider!=='overview') overview(); });
  $('google-toggle').addEventListener('click',()=>{
    if (provider === 'google') return;
    if (configuredKey() && !googleFailed) return loadGoogle(configuredKey());
    $('map-key').value = configuredKey();
    $('settings').showModal();
  });
  $('key-form').addEventListener('submit',e=>{
    e.preventDefault();
    const key = $('map-key').value.trim();
    if (!key) return;
    sessionSet(savedKey,key);
    $('settings').close();
    if (attemptedKey && key !== attemptedKey && window.google?.maps && sessionGet(savedKey) === key) {
      location.reload();
      return;
    }
    loadGoogle(key);
  });
  document.querySelector('[data-action="zoom-in"]').onclick = () => controller?.zoom(1);
  document.querySelector('[data-action="zoom-out"]').onclick = () => controller?.zoom(-1);
  document.querySelector('[data-action="fit"]').onclick = () => controller?.reset();
  $('file-help').hidden = location.protocol !== 'file:';
  buildCoverage();
  hydrateIcons();
  overview();
  renderReport();
  loadPilot();
  if (configuredKey()) loadGoogle(configuredKey());
})();
