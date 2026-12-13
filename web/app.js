(() => {
  'use strict';

  const $ = id => document.getElementById(id);
  const resale = window.resalePanel;
  const catalog = JSON.parse($('resale-areas').textContent);
  const resaleAreas = catalog.length ? catalog : [resale.fallbackArea];
  const resaleIds = new Set(resaleAreas.map(area => area.id));
  const localities = [...resaleAreas, ...window.landLocalities];
  const byId = new Map(localities.map(place => [place.id, place]));
  const money = value => '₹' + Math.round(value).toLocaleString('en-IN');
  const asDate = value => new Date(value + 'T00:00:00Z');
  const formatDate = (value, options = {day:'numeric',month:'short',year:'numeric'}) =>
    new Intl.DateTimeFormat('en-GB', {...options,timeZone:'UTC'}).format(value instanceof Date ? value : asDate(value));
  const latest = place => place.observations?.at(-1);
  const escape = value => String(value).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const link = (url, title) => '<a href="' + escape(url) + '" target="_blank" rel="noopener noreferrer">' + escape(title) + ' ↗</a>';
  const format = {escape, money, formatDate, link};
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

  let active = resaleAreas[0].id;
  let resaleSnapshot;
  let resaleRequest;
  let resaleRefresh;
  let resaleFailed = false;
  let coverageLoading = false;
  let locationRequest;
  let emptyMessage = '';
  let ambiguousSearch = false;
  let pinned = null;
  let tab = 'trend';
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

  function renderAuctionHistory(place) {
    const history = place.observations.map(row => ({time:asDate(row.date).getTime(),rate:row.rate}));
    const first = history[0];
    const last = history.at(-1);
    const minRate = Math.min(...history.map(row => row.rate));
    const maxRate = Math.max(...history.map(row => row.rate));
    const spread = Math.max(maxRate - minRate, maxRate * .06);
    const lo = minRate - spread * .18, hi = maxRate + spread * .18;
    const x = d => last.time === first.time ? 171 : 39 + ((d.time - first.time) / (last.time - first.time)) * 265;
    const y = d => 78 - (d.rate - lo) / (hi - lo) * 66;
    const xy = d => x(d).toFixed(2) + ',' + y(d).toFixed(2);
    const grid = [0,.5,1].map(f => {
      const level = lo + (hi-lo)*f;
      const py = y({rate:level});
      return '<path d="M38 '+py+'H305" stroke="#e0e8de" stroke-dasharray="3 3"/><text x="33" y="'+(py+3)+'" text-anchor="end">'+(level/1000).toFixed(1)+'k</text>';
    }).join('');
    const points = history.map(d => '<circle cx="'+x(d)+'" cy="'+y(d)+'" r="3.1" stroke="white" stroke-width="1.2" fill="#21735a"><title>'+escape(formatDate(new Date(d.time))+' · '+money(d.rate))+'</title></circle>').join('');
    return '<svg class="chart" viewBox="0 0 315 100" preserveAspectRatio="none" role="img" aria-label="'+escape('Historical auction averages for '+place.name)+'">' +
      grid+
      '<polyline fill="none" stroke="#21735a" stroke-width="2.2" points="'+history.map(xy).join(' ')+'"/>'+
      points+'<text x="38" y="96">'+formatDate(new Date(first.time),{month:'short',year:'2-digit'})+'</text>'+
      (first.time === last.time ? '' : '<text x="304" y="96" text-anchor="end">'+formatDate(new Date(last.time),{month:'short',year:'2-digit'})+'</text>')+
      '</svg><p class="note">Reported averages in ₹/sq yd. Different plots may have sold in each round.</p>';
  }

  function renderEvidence(place) {
    const sales = place.observations.slice().reverse().map(o => '<div class="source-row">'+link(o.url,money(o.rate)+' / sq yd · '+formatDate(o.date))+'<small>'+escape(o.publisher+' · '+o.label)+'</small></div>');
    if (place.asking) sales.push('<div class="source-row">'+link(place.asking.url,'Listed asking rate · '+place.asking.dateLabel)+'<small>'+escape(place.asking.publisher+' · '+place.asking.label)+'</small></div>');
    const context = place.context.map(c => '<div class="source-row">'+link(c.url,c.title)+'<small>'+escape(c.publisher+' · Planning context')+'</small><p>'+escape(c.description)+'</p></div>');
    return '<div class="evidence-list" tabindex="0" aria-label="Price and planning references">'+sales.concat(context).join('')+'</div><p class="note">'+escape(place.note)+'</p>';
  }

  function renderResaleBody(place, updateEstimates = false) {
    const body = $('report-body');
    const name = escape(place.name);
    const retry = '<button id="retry-resale" type="button" class="primary">Retry evidence</button>';
    if (resaleSnapshot) {
      const audit = {...resaleSnapshot.audit};
      if (resaleRequest || resaleFailed) {
        for (const key of ['current_rate', 'resale_12m']) {
          if (audit[key].status === 'published') {
            audit[key] = {
              status: 'review_required', estimate: null,
              message: resaleFailed ? 'Could not confirm the latest estimate' : 'Checking release status…'
            };
          }
        }
      }
      if (updateEstimates && $('resale-estimates')) {
        $('resale-estimates').innerHTML = resale.renderTargets(audit, format);
      } else {
        body.innerHTML = resale.render({...resaleSnapshot, audit}, format) + '<div id="resale-feedback"></div>';
      }
      $('resale-feedback').innerHTML = resaleFailed
        ? '<p class="note resale-load" role="status">Could not refresh ' + name +
          '. The dated sales are from the last successful load.</p>' + retry
        : '';
    } else if (resaleFailed) {
      const help = location.protocol === 'file:' ? ' Start the local server to load the evidence.' : '';
      body.innerHTML = '<p class="note resale-load" role="status">' + name + ' evidence could not be loaded.' + help + '</p>' + retry;
    } else {
      body.innerHTML = '<p class="note resale-load" role="status">Loading ' + name + ' evidence…</p>';
    }
  }

  async function loadResale() {
    if (resaleRequest || !resaleIds.has(active)) return;
    const place = byId.get(active);
    clearTimeout(resaleRefresh);
    const request = new AbortController();
    const previous = resaleSnapshot?.snapshot_id;
    const timeout = setTimeout(() => request.abort(), 10000);
    resaleRequest = request;
    resaleFailed = false;
    renderResaleBody(place, Boolean(previous));
    try {
      const snapshot = await resale.fetchEvidence(place.id, request.signal);
      if (resaleRequest === request) resaleSnapshot = snapshot;
    } catch {
      if (resaleRequest === request) resaleFailed = true;
    } finally {
      clearTimeout(timeout);
      if (resaleRequest === request) {
        resaleRequest = undefined;
        renderResaleBody(place, Boolean(previous && previous === resaleSnapshot?.snapshot_id));
        if (!resaleFailed && !document.hidden &&
            ['current_rate', 'resale_12m'].some(key => resaleSnapshot.audit[key].status === 'published')) {
          resaleRefresh = setTimeout(loadResale, 60000);
        }
      }
    }
  }

  function leaveResale() {
    clearTimeout(resaleRefresh);
    resaleRequest?.abort();
    resaleRequest = undefined;
    resaleSnapshot = undefined;
    resaleFailed = false;
  }

  function renderReport() {
    const place = byId.get(active);
    document.querySelectorAll('.locality-item').forEach(button => {
      button.classList.toggle('active',button.dataset.id === active);
      button.setAttribute('aria-pressed',String(button.dataset.id === pinned));
    });
    controller?.setActive(active);
    if (!place) {
      $('report-head').innerHTML = '<div class="empty"><span class="dialog-icon" data-icon="locate"></span>' +
        '<h2>' + escape(emptyMessage || 'No local rate here') + '</h2><p>Select a marked locality or use the list to see its evidence.</p></div>';
      $('report-body').replaceChildren();
      hydrateIcons($('report-head'));
      return;
    }
    const isPinned = pinned === active;
    if (resaleIds.has(place.id)) {
      $('report-head').innerHTML = '<div class="report-top"><span class="eyebrow"><span data-icon="locate"></span>' +
        (isPinned ? 'Pinned locality' : 'Resale evidence') + '</span><a class="back-map" href="#map-title">Back to map ↑</a>' +
        '<button type="button" class="pin-toggle" id="pin" aria-label="' + (isPinned ? 'Unpin locality' : 'Pin this locality') +
        '" aria-pressed="' + isPinned + '"><span data-icon="tack"></span></button></div>' +
        '<h2 class="locality-name">' + escape(place.name) + '</h2><p class="location-detail">' + escape(place.areaLabel) +
        ' · ' + escape(place.precision) + '</p>';
      renderResaleBody(place);
      hydrateIcons($('report-head'));
      return;
    }
    const last = latest(place);
    const referenceCount = place.observations.length + place.context.length + Number(Boolean(place.asking));
    const asking = place.asking ? '<div class="asking-row"><span>Listed asking rate · '+escape(place.asking.dateLabel)+'</span><b>'+link(place.asking.url,money(place.asking.rate))+' / sq yd</b></div>' : '';
    $('report-head').innerHTML = '<div class="report-top"><span class="eyebrow"><span data-icon="locate"></span>'+(isPinned?'Pinned locality':'Locality insight')+'</span><a class="back-map" href="#map-title">Back to map ↑</a><button type="button" class="pin-toggle" id="pin" title="'+(isPinned?'Unpin locality':'Pin this locality')+'" aria-label="'+(isPinned?'Unpin locality':'Pin this locality')+'" aria-pressed="'+isPinned+'"><span data-icon="tack"></span></button></div>'+
      '<h2 class="locality-name">'+escape(place.name)+'</h2><p class="location-detail">'+escape(place.areaLabel)+' · HMDA residential layout</p>'+
      '<div class="rate-box"><div class="rate-label">Latest auction average</div><div class="rate-number">'+money(last.rate)+'<small>/ sq yd</small></div><div class="rate-source">'+formatDate(last.date)+' · '+link(last.url,last.publisher)+'</div>'+asking+'</div>'+
      '<p class="resale-uncovered">No reviewed resale evidence for this locality.</p>'+
      '<div class="tabs" aria-label="Locality information"><button id="show-trend" aria-pressed="'+(tab==='trend')+'">Auction history</button><button id="show-evidence" aria-pressed="'+(tab==='evidence')+'">Evidence ('+referenceCount+')</button></div>';
    $('report-body').innerHTML = tab === 'trend' ? renderAuctionHistory(place) : renderEvidence(place);
    hydrateIcons($('report-head'));
  }

  function activate(id, pin = false) {
    if (!byId.has(id)) return;
    locationRequest?.abort();
    locationRequest = undefined;
    if (pin) pinned = id;
    if (active === id && !pin) return;
    const changed = active !== id;
    if (changed) leaveResale();
    active = id;
    renderReport();
    if (changed) loadResale();
  }
  function pick(id) {
    activate(id,true);
    controller?.focus(id);
    if (window.matchMedia('(max-width:730px)').matches) document.querySelector('.report').scrollIntoView({block:'start'});
    $('search-results').hidden = true;
  }
  function clearPoint(message = '') {
    locationRequest?.abort();
    locationRequest = undefined;
    leaveResale();
    pinned = null;
    active = null;
    emptyMessage = message;
    renderReport();
  }

  async function selectCoordinates(coordinates) {
    clearPoint();
    if (!coordinates || !resaleAreas.some(area => area.boundary_version)) return;
    const request = new AbortController();
    locationRequest = request;
    const timeout = setTimeout(() => request.abort(), 10000);
    try {
      const result = await resale.locate(coordinates, request.signal);
      if (locationRequest !== request) return;
      if (result.status === 'matched') activate(result.areas[0].id, true);
      if (result.status === 'ambiguous') clearPoint('Several reviewed areas meet here');
    } catch {
      if (locationRequest === request) clearPoint('Could not look up this location');
    } finally {
      clearTimeout(timeout);
      if (locationRequest === request) locationRequest = undefined;
    }
  }
  const events = {
    onPreview(id) { if (id && !pinned) activate(id); },
    onSelect(id) {
      activate(id,true);
      if (window.matchMedia('(max-width:730px)').matches) {
        document.querySelector('.report').scrollIntoView({block:'start'});
      }
    },
    onOutside:selectCoordinates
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
    if (event.target.id !== 'retry-resale') return;
    $('report-body').focus({preventScroll:true});
    loadResale();
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) clearTimeout(resaleRefresh);
    else {
      if (resaleSnapshot) loadResale();
      loadCoverage();
    }
  });
  window.addEventListener('pageshow', event => {
    if (!event.persisted) return;
    loadResale();
    loadCoverage();
  });

  function buildCoverage() {
    $('locality-grid').innerHTML = localities.map(place => {
      const observation = latest(place);
      const summary = observation ? money(observation.rate) + ' auction avg.' : 'Resale evidence';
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
    const {matches, ambiguity} = resale.search(localities, $('search').value);
    ambiguousSearch = Boolean(ambiguity);
    $('search-results').innerHTML = matches.length
      ? (ambiguity ? '<p role="status">' + escape(ambiguity) + '</p>' : '') + matches.map(place =>
        '<button type="button" data-id="' + escape(place.id) + '">' + escape(place.name) +
        '<small>' + escape(place.areaLabel) + '</small></button>').join('')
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
    if (e.key === 'Enter' && e.target === $('search') && !$('search-results').hidden && matches.length === 1 && !ambiguousSearch) {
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
  async function loadCoverage() {
    const panel = $('resale-comparison');
    if (location.protocol === 'file:') {
      panel.textContent = 'Start the local server to load the resale coverage comparison.';
      return;
    }
    if (coverageLoading) return;
    coverageLoading = true;
    const request = new AbortController();
    const timeout = setTimeout(() => request.abort(), 10000);
    try {
      const report = await resale.fetchCoverage(request.signal);
      panel.innerHTML = resale.renderCoverage(report, format);
    } catch {
      panel.innerHTML = '<p class="note" role="status">Could not load the coverage comparison.</p>' +
        '<button type="button" id="retry-coverage" class="primary">Retry comparison</button>';
    } finally {
      clearTimeout(timeout);
      coverageLoading = false;
    }
  }
  $('resale-comparison').addEventListener('click', event => {
    const button = event.target.closest('button');
    if (button?.id === 'retry-coverage') loadCoverage();
    if (!button?.dataset.id) return;
    pick(button.dataset.id);
    $('report-body').focus({preventScroll:true});
    document.querySelector('.report').scrollIntoView({block:'start'});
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
  loadResale();
  loadCoverage();
  if (configuredKey()) loadGoogle(configuredKey());
})();
