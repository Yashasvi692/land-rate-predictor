const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const {test} = require('node:test');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const read = name => readFileSync(path.join(root, 'web', name), 'utf8');
const fixtures = JSON.parse(execFileSync('python', ['-B', '-c', [
  'import json, resale_coverage as coverage',
  'from datetime import date',
  'day = date(2026, 12, 13)',
  'matrix = coverage.coverage_matrix(as_of=day)',
  'panels = {}',
  'for area_id in coverage.LOCATIONS:',
  '    snapshot, audit = coverage.area_evidence(area_id, as_of=day)',
  '    panels[area_id] = dict(snapshot, area=audit["area"], snapshot_id=audit["snapshot_id"], audit=audit)',
  'print(json.dumps(dict(matrix=matrix, panels=panels)))',
].join('\n')], {cwd: root, encoding: 'utf8'}));
const panelCode = read('resale.js');
const response = data => ({ok: true, json: async () => data});
const places = fixtures.matrix.areas.map(row => row.area);
const format = {
  escape: value => String(value).replaceAll('<', '&lt;').replaceAll('"', '&quot;'),
  money: value => '₹' + Math.round(value).toLocaleString('en-IN'),
  formatDate: value => value,
  link: (url, name) => '<a href="' + url + '">' + name + '</a>',
};

function panel(fetch) {
  const context = {window: {}, fetch, URLSearchParams};
  vm.runInNewContext(panelCode, context);
  return context.window.resalePanel;
}

test('Ameenpur resolves to the audited village and Vampuguda asks for disambiguation', () => {
  const {search} = panel();
  assert.equal(search(places, 'Ameenpur').matches[0].id, 'ameenapur');
  const alias = search(places, '  Vampu Guda  ');
  assert.equal(alias.matches[0].id, 'kapra-vampuguda');
  assert.match(alias.ambiguity, /Kadthal is a different locality/);
  assert.equal(search(places, 'Vampuguda Kadthal').matches.length, 0);
  assert.equal(search(places, 'Vampuguda Kapra').ambiguity, undefined);
  assert.equal(search(places, 'Vampuguda Kapra').matches[0].id, 'kapra-vampuguda');
});

test('the two newer panels show their own dates, counts and uncertainty', () => {
  const {render} = panel();
  const western = render(fixtures.panels.ameenapur, format);
  const eastern = render(fixtures.panels['kapra-vampuguda'], format);
  assert.match(western, /Quarterly Ameenapur coverage/);
  assert.match(western, /Observed quarters<\/dt><dd>3 of 35/);
  assert.match(western, /2025-08-21/);
  assert.match(western, /Vacancy is unverified for 4 of 4/);
  assert.match(eastern, /Quarterly Kapra\/Vampuguda coverage/);
  assert.match(eastern, /Observed quarters<\/dt><dd>1 of 35/);
  assert.match(eastern, /2021-10-22/);
  assert.match(eastern, /Vacancy is confirmed for 2/);
  assert.match(eastern, /one acquisition group/);
  assert.doesNotMatch(eastern, /2025-08-21/);
});

test('comparison renders both target decisions and keeps unknown quarters explicit', () => {
  const view = structuredClone(fixtures.matrix);
  view.areas[0].targets[0].status = 'published';
  const html = panel().renderCoverage(view, format);
  assert.match(html, /data-id="yapral"[\s\S]*?<td>Published<\/td><td>Insufficient comparable quarters<\/td>/);
  assert.match(html, /data-id="ameenapur"[\s\S]*?Approximate locality point[\s\S]*?3 observed · 32 unknown/);
  assert.match(html, /1 observed · 34 unknown/);
  assert.match(html, /2025-08-21/);
});

test('evidence fetch validates the selected stable ID even for a valid but wrong-area snapshot', async () => {
  const controller = new AbortController();
  const request = panel(async (url, options) => {
    assert.equal(url, '/api/v1/areas/ameenapur/evidence');
    assert.equal(options.signal, controller.signal);
    assert.equal(options.cache, 'no-store');
    return response(fixtures.panels.yapral);
  });
  await assert.rejects(request.fetchEvidence('ameenapur', controller.signal), /mismatched resale snapshot/);
});

function explorer(fetch, areas = places) {
  const nodes = new Map();
  const get = id => {
    if (!nodes.has(id)) {
      nodes.set(id, {
        textContent: '', dataset: {},
        querySelectorAll: () => [],
        addEventListener() {}, setAttribute() {}, replaceChildren() {},
      });
    }
    return nodes.get(id);
  };
  get('resale-areas').textContent = JSON.stringify(areas);
  const document = {
    getElementById: get, querySelector: selector => get(selector), querySelectorAll: () => [],
    addEventListener() {},
  };
  get('meta[name="google-maps-api-key"]').content = '';
  const window = {
    landLocalities: [], addEventListener() {}, matchMedia: () => ({matches: false}),
    startLandOverviewMap(options) {
      window.mapActions = options;
      return {setActive() {}};
    },
  };
  const context = {window, document, fetch, location: {protocol: 'http:'}, AbortController, URLSearchParams, setTimeout, clearTimeout};
  vm.runInNewContext(panelCode, context);
  vm.runInNewContext(read('app.js'), context);
  return {get, actions: window.mapActions};
}

const settle = () => new Promise(resolve => setImmediate(resolve));

test('rapid previews ignore older results even when the old request completes after the new area', async () => {
  const pending = new Map();
  const view = explorer((url, options) => {
    if (url === '/api/v1/areas') return response(fixtures.matrix);
    const id = url.split('/')[4];
    return new Promise(resolve => pending.set(id, {resolve, signal: options.signal}));
  });
  view.actions.onPreview('ameenapur');
  view.actions.onPreview('kapra-vampuguda');
  assert.equal(pending.get('yapral').signal.aborted, true);
  assert.equal(pending.get('ameenapur').signal.aborted, true);
  pending.get('kapra-vampuguda').resolve(response(fixtures.panels['kapra-vampuguda']));
  await settle();
  const body = view.get('report-body').innerHTML;
  assert.match(body, /Quarterly Kapra\/Vampuguda coverage/);
  pending.get('ameenapur').resolve(response(fixtures.panels.ameenapur));
  pending.get('yapral').resolve(response(fixtures.panels.yapral));
  await settle();
  assert.equal(view.get('report-body').innerHTML, body);
});

test('map selection reads the correctly matched boundary and clears the panel on overlap', async () => {
  const scoped = places.map(place => ({...place, boundary_version: 'synthetic', precision: 'Test layout boundary'}));
  const view = explorer(url => {
    if (url === '/api/v1/areas') return response(fixtures.matrix);
    if (url.startsWith('/api/v1/areas/locate?')) {
      const lng = Number(new URLSearchParams(url.split('?')[1]).get('lng'));
      if (lng === 78.55) return response({status: 'ambiguous', areas: scoped.slice(0, 2)});
      return response({status: 'matched', areas: [scoped[lng < 78.55 ? 0 : 1]]});
    }
    return response(fixtures.panels[url.split('/')[4]]);
  }, scoped);
  await view.actions.onOutside({lat: 17.49, lng: 78.54});
  await settle();
  assert.match(view.get('report-head').innerHTML, /Yapral[\s\S]*Test layout boundary/);
  assert.match(view.get('report-body').innerHTML, /Insufficient recent comparable sales/);
  await view.actions.onOutside({lat: 17.49, lng: 78.56});
  await settle();
  assert.match(view.get('report-head').innerHTML, /Kapra\/Vampuguda[\s\S]*Test layout boundary/);
  assert.match(view.get('report-body').innerHTML, /Comparable sales need further review/);
  await view.actions.onOutside({lat: 17.49, lng: 78.55});
  assert.match(view.get('report-head').innerHTML, /Several reviewed areas meet here/);
});
