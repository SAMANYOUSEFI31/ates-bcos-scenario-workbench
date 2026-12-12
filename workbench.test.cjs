const assert = require('node:assert/strict');
const { once } = require('node:events');
const { Readable } = require('node:stream');
const { test } = require('node:test');
const { JSDOM } = require('jsdom');
const { loadEngine, createServer } = require('./server.cjs');
const { readFile } = require('node:fs/promises');

test('BCOS 4.7.1 engine, local API and RTL workbench', async t => {
  const python = await loadEngine();
  const engine471 = await readFile('./ates_bcos_v4_7_1.py');
  const engine45 = await readFile('./ates_bcos_v4_5.py');
  python.FS.writeFile('/ates_bcos_v4_5.py', engine45);
  await t.test('both source engines pass their unchanged audits', () => {
    assert.equal(python.runPython("sys.argv=['ates_bcos_v4_7_1.py', '--audit']; engine.main()"), 0);
    assert.equal(python.runPython("import ates_bcos_v4_5 as baseline; sys.argv=['ates_bcos_v4_5.py', '--audit']; baseline.main()"), 0);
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
    return JSON.parse(python.runPython(`json.dumps(engine.advise(json.loads(${JSON.stringify(raw)})), allow_nan=False)`));
  }

  const page = await dispatch('/');
  assert.equal(page.status, 200);
  assert.equal(page.headers.get('Allow-Connection-Allowlist-From'), '*');
  const dom = new JSDOM(await page.text(), { url: base });
  t.after(() => dom.window.close());
  const { document, Event } = dom.window;
  let sent, imported, downloaded;
  const fileContent = () => imported;
  const realURL = global.URL;
  const originalGlobals = new Map();
  const blobStore = new Map();
  const harness = {
    document,
    confirm: () => true,
    fetch: async (url, options) => {
      if (options.body) sent = JSON.parse(options.body);
      const response = await dispatch(url, options);
      assert.equal(response.headers.get('Allow-Connection-Allowlist-From'), '*');
      return response;
    },
  };
  for (const [key, value] of Object.entries(harness)) {
    originalGlobals.set(key, Object.getOwnPropertyDescriptor(global, key));
    Object.defineProperty(global, key, { configurable: true, writable: true, value });
    t.after(() => {
      const descriptor = originalGlobals.get(key);
      if (descriptor) Object.defineProperty(global, key, descriptor);
      else delete global[key];
    });
  }
  const create = realURL.createObjectURL;
  const revoke = realURL.revokeObjectURL;
  realURL.createObjectURL = blob => {
    const key = `blob:workbench-${blobStore.size}`;
    blobStore.set(key, blob);
    return key;
  };
  realURL.revokeObjectURL = () => {};
  t.after(() => { realURL.createObjectURL = create; realURL.revokeObjectURL = revoke; });
  dom.window.HTMLAnchorElement.prototype.click = function () {
    downloaded = { name: this.download, blob: blobStore.get(this.href) };
  };
  const $ = id => document.getElementById(id);
  Object.defineProperty($('file'), 'files', {
    get: () => imported == null ? [] : [{ text: async () => fileContent() }],
  });
  await import(`./app.mjs?workbench-test=${Date.now()}`);
  assert.equal(document.documentElement.dir, 'rtl');
  assert.equal($('chart').dir, 'ltr');
  assert.match($('header-version').textContent, /4\.7\.1/);

  function input(id, value) {
    const control = $(id);
    if (control.type === 'checkbox') control.checked = value;
    else control.value = value;
    control.dispatchEvent(new Event('input', { bubbles: true }));
    control.dispatchEvent(new Event('change', { bubbles: true }));
  }
  const click = id => $(id).onclick();
  const submit = () => $('project').onsubmit(new Event('submit', { cancelable: true }));
  async function analyze(action, next) {
    sent = null;
    await submit();
    assert.ok(sent, 'analysis request should reach the local engine');
    assert.ok($('raw').textContent, `analysis response should render: ${$('notice').textContent}; input=${JSON.stringify(sent)}`);
    const actual = JSON.parse($('raw').textContent);
    assert.deepEqual(actual, direct(sent));
    if (action !== undefined) assert.equal(actual.action, action);
    if (next !== undefined) assert.equal(actual.next_distance_m, next);
    return actual;
  }
  function record(distance, qualityValue = 'checked', thermal = 'pass', hydraulic = 'pass', layoutId = '') {
    input('distance_m', distance);
    input('layout_id', layoutId);
    input('quality', qualityValue);
    if (qualityValue === 'checked') {
      input('thermal', thermal);
      input('hydraulic', hydraulic);
    }
    $('run-form').onsubmit(new Event('submit', { cancelable: true }));
  }
  const loadSample = async () => {
    await $('sample').onclick();
    assert.equal($('synthetic').hidden, false);
  };

  await t.test('cold start without layouts shows only an explicit geometry reference', async () => {
    await loadSample();
    input('layout_options_m', '');
    input('layouts_json', '');
    const output = await analyze('cold_start_shortlist', 159.7089132049271);
    assert.match($('decision').textContent, /مرجع هندسی، نه محل تأییدشده برای چاه/);
    assert.equal(document.querySelectorAll('.point.next').length, 0);
    assert.ok(output.stage3.length > 0);
    assert.match($('chart').textContent, / m/);
    assert.equal($('status').textContent, 'تحلیل به‌روز');
  });

  await t.test('goal workflow records stamped evidence, recommends 140, then stops', async () => {
    await loadSample();
    input('goal', 'meet_spacing_goal');
    input('decision_max_m', 140);
    await analyze('first_test', 140);
    record(160);
    assert.match($('status').textContent, /نیازمند محاسبه مجدد/);
    assert.equal($('export-analysis').disabled, true);
    let output = await analyze('test_decision_option', 140);
    for (const distance of [150, 155]) {
      assert.ok(output.outside_decision_goal_m.includes(distance));
      const row = [...$('comparison').rows].find(
        item => item.cells[0].querySelector('button')?.textContent === String(distance),
      );
      assert.ok(row, `comparison row ${distance} should be rendered`);
      assert.match(row.cells[1].textContent, /بیرون از هدف/);
      assert.doesNotMatch(row.cells[3].textContent, /رد/);
    }
    record(140);
    output = await analyze('stop_goal_met', null);
    assert.equal(output.next_distance_m, null);
    assert.equal(document.querySelectorAll('.point.next').length, 0);
    assert.match($('decision').textContent, /آزمون تازه پیشنهاد نمی‌کند/);
  });

  await t.test('invalid or partial runs never become a full pass', async () => {
    await loadSample();
    input('layout_options_m', '140, 150');
    await analyze('first_test', 150);
    input('quality', 'invalid');
    assert.equal($('thermal').disabled, true);
    assert.equal($('hydraulic').disabled, true);
    record(150, 'invalid');
    let output = await analyze('review_existing_runs', null);
    assert.equal(output.shortest_reported_pass_m, null);
    assert.equal(output.stage3.find(row => row.distance_m === 150).run_evidence, 'unresolved');

    await loadSample();
    input('layout_options_m', '140, 150');
    await analyze('first_test', 150);
    record(150, 'checked', 'pass', 'unknown');
    output = await analyze('review_existing_runs', null);
    assert.equal(output.shortest_reported_pass_m, null);
    assert.equal(output.action.startsWith('stop_goal_met'), false);
    assert.match($('comparison').textContent, /نامعلوم/);
  });

  await t.test('structured same-distance layouts remain separate and require identity', async () => {
    await loadSample();
    input('layout_options_m', '');
    input('layouts_json', '[{"layout_id":"NS-150","distance_m":150},{"layout_id":"EW-150","distance_m":150}]');
    await analyze('first_test', 150);
    record(150);
    assert.match($('layout_id-error').textContent, /شناسه دقیق/);
    input('layout_id', 'NS-150');
    record(150, 'checked', 'pass', 'pass', 'NS-150');
    const output = await analyze('stop_goal_met', null);
    assert.equal(output.shortest_reported_pass_layout_id, 'NS-150');
    assert.ok([...$('comparison').rows].some(row => row.querySelector('.layout-id')?.textContent === 'EW-150'));
  });

  await t.test('local interval is shown only when 4.7.1 returns it', async () => {
    await loadSample();
    input('goal', 'shortest_listed');
    await analyze('first_test', 160);
    record(160);
    await analyze('test_shorter_without_extrapolation', 155);
    record(130, 'checked', 'fail', 'unknown');
    let output = await analyze('test_shorter_without_extrapolation', 155);
    assert.equal(output.tested_thermal_transition_m, null);
    assert.doesNotMatch($('chart').textContent, /بازه بین دو نتیجه آزموده‌شده/);
    input('assume_local_thermal_order', true);
    output = await analyze('split_local_candidates', 145);
    assert.deepEqual(output.tested_thermal_transition_m, [130, 160]);
    assert.match($('chart').textContent, /بازه بین دو نتیجه آزموده‌شده/);
    assert.match($('chart').textContent, /نتیجه داخل بازه نامعلوم است/);
  });

  await t.test('JSON import/export, series isolation, flow mode and invalid input', async () => {
    await loadSample();
    click('export');
    assert.equal(downloaded.name, 'ates-bcos-4.7.1-project.json');
    const savedProject = JSON.parse(await downloaded.blob.text());
    assert.equal(savedProject.workbench_synthetic, true);
    assert.equal(savedProject.model_version, 'mm-v1');
    imported = await downloaded.blob.text();
    await $('file').onchange();
    assert.match($('notice').textContent, /بارگذاری شد/);
    sent = null;
    await submit();
    assert.ok(sent);
    assert.deepEqual(JSON.parse($('raw').textContent), direct(sent));
    click('new-series');
    assert.equal($('run-count').textContent, '0');
    assert.equal($('assume_local_thermal_order').checked, false);
    input('archive', '0');
    assert.equal($('series_id').disabled, false);

    await loadSample();
    input('volume_mode', 'flow');
    input('flow_m3_s', 0.04);
    input('injection_days', 90);
    input('load_factor', 0.8);
    await analyze(undefined, undefined);
    assert.equal(Object.hasOwn(sent, 'volume_m3'), false);
    assert.equal(sent.flow_m3_s, 0.04);
    assert.equal(sent.load_factor, 0.8);

    click('empty');
    input('thickness_m', 0);
    sent = null;
    await submit();
    assert.equal($('thickness_m').getAttribute('aria-invalid'), 'true');
    assert.equal(sent, null);
    const invalid = await dispatch('/api/analyze', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: '[]',
    });
    assert.equal(invalid.status, 422);
    assert.match((await invalid.json()).error, /JSON object/);
  });
});
