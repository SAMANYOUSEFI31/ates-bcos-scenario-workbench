const assert = require('node:assert/strict');
const { once } = require('node:events');
const { Readable } = require('node:stream');
const { test } = require('node:test');
const { JSDOM } = require('jsdom');
const { loadEngine, createServer } = require('./server.cjs');

test('original audit, HTTP and interactive DOM against direct advise()', async t => {
  const python = await loadEngine();
  await t.test('unchanged engine audit', () => {
    assert.equal(python.runPython("sys.argv=['ates_bcos_v4_5.py', '--audit']; engine.main()"), 0);
  });
  const server = createServer(python);
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => new Promise(resolve => server.close(resolve)));
  const base = `http://127.0.0.1:${server.address().port}`;
  const handle = server.listeners('request')[0];
  function dispatch(url, { method = 'GET', headers = {}, body } = {}) {
    const req = Object.assign(Readable.from(body == null ? [] : [Buffer.from(body)]), {
      url, method, headers: Object.fromEntries(new Headers(headers)),
    });
    return new Promise((resolve, reject) => {
      let head;
      const res = {
        get headersSent() { return head !== undefined; },
        writeHead(status, responseHeaders) { head = { status, headers: responseHeaders }; },
        end(content) { resolve(new Response(content, head)); },
        destroy() { reject(new Error('Response destroyed')); },
      };
      handle(req, res).catch(reject);
    });
  }
  function direct(project) {
    const raw = JSON.stringify(project);
    return JSON.parse(python.runPython(`json.dumps(engine.advise(json.loads(${JSON.stringify(raw)})))`));
  }
  const response = await dispatch('/');
  assert.equal(response.headers.get('Allow-Connection-Allowlist-From'), '*');
  const dom = new JSDOM(await response.text(), { url: base });
  t.after(() => dom.window.close());
  const { document, Event } = dom.window;
  let sent, fileToImport;
  const realURL = global.URL;
  const blobStore = new Map();
  let download;
  const harness = {
    document,
    confirm: () => true,
    fetch: async (path, options) => {
      if (options.body) sent = JSON.parse(options.body);
      const res = await dispatch(path, options);
      assert.equal(res.headers.get('Allow-Connection-Allowlist-From'), '*');
      assert.equal(res.status, 200);
      return res;
    },
  };
  for (const key of Object.keys(harness)) {
    const original = Object.getOwnPropertyDescriptor(global, key);
    Object.defineProperty(global, key, { configurable: true, writable: true, value: harness[key] });
    t.after(() => original ? Object.defineProperty(global, key, original) : delete global[key]);
  }
  const create = realURL.createObjectURL, revoke = realURL.revokeObjectURL;
  realURL.createObjectURL = blob => { blobStore.set('blob:workbench', blob); return 'blob:workbench'; };
  realURL.revokeObjectURL = () => {};
  t.after(() => { realURL.createObjectURL = create; realURL.revokeObjectURL = revoke; });
  dom.window.HTMLAnchorElement.prototype.click = function () { download = { name: this.download, blob: blobStore.get(this.href) }; };
  const $ = id => document.getElementById(id);
  Object.defineProperty($('file'), 'files', { get: () => fileToImport ? [{ text: async () => fileToImport }] : [] });
  await import('./app.mjs');
  assert.equal(document.documentElement.dir, 'rtl');
  assert.equal($('chart').dir, 'ltr');

  function input(id, value) {
    const control = $(id);
    if (control.type === 'checkbox') control.checked = value; else control.value = value;
    control.dispatchEvent(new Event('input', { bubbles: true }));
    control.dispatchEvent(new Event('change', { bubbles: true }));
  }
  const click = id => $(id).onclick();
  const submit = () => $('project').onsubmit(new Event('submit', { cancelable: true }));
  async function analyze(action, next) {
    await submit();
    const output = JSON.parse($('raw').textContent);
    assert.deepEqual(output, direct(sent));
    assert.equal(output.action, action);
    assert.equal(output.next_distance_m, next);
    return output;
  }
  function record(distance, q = 'checked', thermal = 'pass', hydraulic = 'pass') {
    input('distance_m', distance); input('quality', q);
    if (q === 'checked') { input('thermal', thermal); input('hydraulic', hydraulic); }
    $('run-form').onsubmit(new Event('submit', { cancelable: true }));
  }
  const load = () => click('sample');

  await t.test('sample, cold-start reference and explicit preference', async () => {
    await load();
    assert.equal($('synthetic').hidden, false);
    await analyze('first_test', 160);
    input('layout_options_m', '');
    await submit();
    const output = JSON.parse($('raw').textContent);
    assert.deepEqual(output, direct(sent));
    assert.equal(output.action, 'geometry_reference_only');
    assert.match($('decision').textContent, /مرجع هندسی، نه محل تأییدشده/);
    assert.equal(document.querySelectorAll('.point.next').length, 0);
    input('layout_options_m', '140, 150, 160'); input('preferred_m', 150);
    await analyze('first_test', 150);
    input('preferred_m', 155);
    await analyze('first_test', 160);
    click('add-preferred');
    await analyze('first_test', 155);
    input('land_max_m', 150);
    const constrained = await analyze('first_test', 150);
    assert.deepEqual(constrained.excluded_by_land_m, [155, 160]);
    assert.match($('chart').textContent, /سقف زمین/);
    input('volume_mode', 'flow'); input('flow_m3_s', .04); input('injection_days', 90);
    await analyze('first_test', 150);
    assert.equal(Object.hasOwn(sent, 'volume_m3'), false);
  });

  await t.test('goal path, stale result, visual comparison and stop', async () => {
    await load();
    input('goal', 'meet_spacing_goal'); input('decision_max_m', 140);
    await analyze('first_test', 140);
    record(160);
    assert.match($('status').textContent, /نیازمند محاسبه مجدد/);
    assert.equal($('export-analysis').disabled, true);
    const output = await analyze('test_decision_option', 140);
    for (const x of [150, 155]) {
      assert.ok(output.outside_decision_goal_m.includes(x));
      const row = [...$('comparison').rows].find(r => r.cells[0].textContent === String(x));
      assert.match(row.cells[1].textContent, /بیرون از هدف/);
      assert.doesNotMatch(row.cells[3].textContent, /رد/);
    }
    const row = [...$('comparison').rows].find(r => r.cells[0].textContent === '140');
    row.querySelector('button').click();
    assert.equal(document.querySelector('.point.next').getAttribute('aria-pressed'), 'true');
    record(140);
    await analyze('stop_goal_met', null);
    assert.equal(document.querySelectorAll('.point.next').length, 0);
  });

  await t.test('invalid and partial evidence, edit and delete', async () => {
    await load();
    input('layout_options_m', '150');
    input('quality', 'checked'); input('thermal', 'pass'); input('quality', 'invalid');
    assert.equal($('thermal').value, 'unknown'); assert.equal($('hydraulic').disabled, true);
    record(150, 'invalid');
    assert.equal((await analyze('review_existing_runs', null)).shortest_reported_pass_m, null);
    $('history').querySelector('button').click();
    record(150, 'checked', 'pass', 'unknown');
    assert.equal((await analyze('review_existing_runs', null)).shortest_reported_pass_m, null);
    assert.match($('comparison').textContent, /نامعلوم/);
    $('history').querySelectorAll('button')[1].click();
    assert.equal($('run-count').textContent, '0');
  });

  await t.test('local interval is rendered only when returned', async () => {
    await load();
    input('goal', 'shortest_listed'); record(160); record(130, 'checked', 'fail');
    await analyze('test_shorter_without_extrapolation', 155);
    assert.doesNotMatch($('chart').textContent, /بازه بین دو نتیجه/);
    input('assume_local_thermal_order', true);
    const output = await analyze('split_local_candidates', 145);
    assert.deepEqual(output.tested_thermal_transition_m, [130, 160]);
    assert.match($('chart').textContent, /بازه بین دو نتیجه آزموده‌شده/);
  });

  await t.test('input/output JSON, series isolation and field error', async () => {
    click('export-analysis');
    assert.equal(download.name, 'ates-analysis.json');
    assert.deepEqual(JSON.parse(await download.blob.text()), direct(sent));
    click('export');
    assert.equal(download.name, 'ates-project.json');
    fileToImport = await download.blob.text();
    assert.deepEqual(JSON.parse(fileToImport), sent);
    click('new-series');
    assert.equal($('run-count').textContent, '0');
    assert.equal($('assume_local_thermal_order').checked, false);
    await analyze('first_test', 160);
    input('archive', '0');
    assert.equal($('run-count').textContent, '2');
    assert.equal($('series_id').disabled, true);
    await analyze('split_local_candidates', 145);
    click('empty');
    await $('file').onchange();
    assert.equal($('synthetic').hidden, false);
    await analyze('split_local_candidates', 145);
    click('empty');
    input('thickness_m', 0);
    sent = null;
    await submit();
    assert.equal($('thickness_m').getAttribute('aria-invalid'), 'true');
    assert.equal(sent, null);
    const invalid = await dispatch('/api/analyze', { method: 'POST', headers: { 'content-type': 'application/json' }, body: '[]' });
    assert.equal(invalid.status, 422);
    assert.match((await invalid.json()).error, /JSON object/);
    assert.equal(invalid.headers.get('Allow-Connection-Allowlist-From'), '*');
  });
});
