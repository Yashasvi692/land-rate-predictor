const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const {test} = require('node:test');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const moduleCode = readFileSync(path.join(root, 'web', 'resale.js'), 'utf8');
const snapshot = JSON.parse(execFileSync('python', ['-B', '-c', [
  'import json, resale, resale_audit',
  'from datetime import date',
  'snapshot = resale.build_snapshot(resale.SEED, resale.SEED_END)',
  'audit = resale_audit.audit_snapshot(snapshot, as_of=date(2026, 12, 13))',
  'print(json.dumps(dict(snapshot, snapshot_id=audit["snapshot_id"], audit=audit)))'
].join('\n')], {cwd: root, encoding: 'utf8'}));

function resalePanel(fetch) {
  const context = {window: {}, fetch};
  vm.runInNewContext(moduleCode, context);
  return context.window.yapralResale;
}

const escape = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('"', '&quot;');
const formatDate = value => new Intl.DateTimeFormat('en-GB', {
  day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
}).format(new Date(value));
const format = {
  escape, formatDate,
  money: value => '₹' + Math.round(value).toLocaleString('en-IN'),
  link: (url, label) => '<a href="' + escape(url) + '">' + escape(label) + '</a>',
};

test('Yapral displays the two verdicts and the dated, source-linked evidence', () => {
  const html = resalePanel().render(snapshot, format);
  assert.match(html, /Current registered rate<\/span><strong>Insufficient recent comparable sales/);
  assert.match(html, /12-month resale trend<\/span><strong>Insufficient comparable quarters/);
  assert.match(html, /Candidate histories<\/dt><dd>4/);
  assert.match(html, /Observed quarters<\/dt><dd>3 of 35/);
  assert.match(html, /Latest candidate sale<\/dt><dd>12 May 2022/);
  assert.match(html, /Vacancy is unverified for 4 of 4 candidate histories/);
  assert.match(html, /Declared consideration[\s\S]*Stamp valuation[\s\S]*Declared rate/);
  assert.match(html, /href="https:\/\/img\.staticmb\.com\/[^"]+"[^>]*>Registration extract · Deed 3495\/2022/);
  assert.match(html, /Other reviewed records <span>8<\/span>/);
});

test('a corrected snapshot changes only its affected status and labels missing quarters', () => {
  const updated = structuredClone(snapshot);
  updated.audit.current_rate.message = 'Comparable sales need further review';
  updated.audit.summary.candidate_observation_ids = updated.audit.summary.candidate_observation_ids.slice(1);
  updated.audit.summary.candidate_histories = 3;
  updated.audit.coverage.find(row => row.quarter === '2024-Q1').state = 'verified_no_candidates';
  const html = resalePanel().render(updated, format);
  assert.match(html, /Current registered rate<\/span><strong>Comparable sales need further review/);
  assert.match(html, /12-month resale trend<\/span><strong>Insufficient comparable quarters/);
  assert.match(html, /2024 Q1<\/th><td>0<\/td><td>Complete extract, no reviewed candidates/);
  assert.match(html, /2024 Q2<\/th><td>—<\/td><td>Coverage unknown/);
  assert.equal((html.split('Other reviewed records')[0].match(/class="resale-sale"/g) ?? []).length, 3);
});

test('the map requests an uncached snapshot and supplies the selection cancellation signal', async () => {
  const controller = new AbortController();
  const panel = resalePanel(async (url, options) => {
    assert.equal(url, '/api/v1/areas/yapral/evidence');
    assert.equal(options.cache, 'no-store');
    assert.equal(options.signal, controller.signal);
    return {ok: true, json: async () => snapshot};
  });
  assert.equal(await panel.fetchEvidence(controller.signal), snapshot);
});

test('a service failure or mismatched evidence is handled as a load error', async () => {
  await assert.rejects(resalePanel(async () => ({ok: false})).fetchEvidence(), /evidence is unavailable/);
  const mismatched = {...snapshot, audit: {...snapshot.audit, snapshot_id: 'older-snapshot'}};
  const panel = resalePanel(async () => ({ok: true, json: async () => mismatched}));
  await assert.rejects(panel.fetchEvidence(), /Incomplete Yapral snapshot/);
});
