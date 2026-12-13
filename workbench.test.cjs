const assert = require('node:assert/strict');
const { once } = require('node:events');
const { Readable } = require('node:stream');
const { test } = require('node:test');
const { JSDOM } = require('jsdom');
const { loadEngine, createServer } = require('./server.cjs');

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

test('BCOS v5.4 engine, local API and RTL workbench', async t => {
  const python = await loadEngine();
  const py = (expr, value) => JSON.parse(python.runPython(
    `json.dumps(${expr}, allow_nan=False)`.replace('$DATA', `json.loads(${JSON.stringify(JSON.stringify(value ?? null))})`)));
  const direct = payload => py('engine.advise($DATA)', payload);

  await t.test('engine v5.4 passes its unchanged 47-test audit', () => {
    const summary = python.runPython(`
import io, unittest
_buf = io.StringIO()
_res = unittest.TextTestRunner(stream=_buf, verbosity=0).run(unittest.defaultTestLoader.loadTestsFromTestCase(engine.Audit))
f"{_res.testsRun}:{_res.wasSuccessful()}"`);
    assert.equal(summary, '47:True');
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

  await t.test('local API exposes only engine operations and rejects invalid input', async () => {
    const info = await (await dispatch('/api/engine')).json();
    assert.match(info.title, /BCOS v5\.4/);
    assert.equal(info.file, 'ates_bcos_v5_4.py');
    assert.deepEqual(info.template, py('engine.EMPTY_TEMPLATE'));
    assert.equal((await dispatch('/api/sample')).status, 404);
    const bad = await dispatch('/api/analyze', { method: 'POST', headers: { 'content-type': 'application/json' }, body: '[]' });
    assert.equal(bad.status, 422);
    assert.match((await bad.json()).error, /JSON object/);
    const broken = await dispatch('/api/analyze', { method: 'POST', headers: { 'content-type': 'application/json' }, body: '{' });
    assert.equal(broken.status, 422);
  });

  const page = await dispatch('/');
  assert.equal(page.headers.get('Allow-Connection-Allowlist-From'), '*');
  const dom = new JSDOM(await page.text(), { url: base });
  t.after(() => dom.window.close());
  const { document, Event } = dom.window;
  const requests = [];
  let imported;
  let downloaded;
  const blobs = new Map();
  const globals = {
    document,
    localStorage: dom.window.localStorage,
    fetch: async (url, options = {}) => {
      if (options.body) requests.push({ url, body: JSON.parse(options.body) });
      const response = await dispatch(url, options);
      assert.equal(response.headers.get('Allow-Connection-Allowlist-From'), '*');
      return response;
    },
  };
  for (const [key, value] of Object.entries(globals)) {
    const original = Object.getOwnPropertyDescriptor(global, key);
    Object.defineProperty(global, key, { configurable: true, writable: true, value });
    t.after(() => (original ? Object.defineProperty(global, key, original) : delete global[key]));
  }
  const create = URL.createObjectURL;
  URL.createObjectURL = blob => {
    const key = `blob:test-${blobs.size}`;
    blobs.set(key, blob);
    return key;
  };
  t.after(() => { URL.createObjectURL = create; });
  dom.window.HTMLAnchorElement.prototype.click = function click() {
    downloaded = { name: this.download, blob: blobs.get(this.href) };
  };
  const $ = id => document.getElementById(id);
  Object.defineProperty($('file'), 'files', { get: () => (imported ? [{ name: imported.name, text: async () => imported.text }] : []) });

  const app = await import(`./app.mjs?test=${Date.now()}`);
  await app.ready;
  const { state } = app.testHooks;

  async function waitFor(check, label, timeout = 4000) {
    const start = Date.now();
    for (;;) {
      const value = check();
      if (value) return value;
      if (Date.now() - start > timeout) throw new Error(`Timed out waiting for ${label}`);
      await sleep(5);
    }
  }
  function set(id, value) {
    const control = $(id);
    assert.ok(control, `missing control ${id}`);
    if (control.type === 'checkbox') control.checked = value;
    else control.value = value;
    control.dispatchEvent(new Event('input', { bubbles: true }));
    control.dispatchEvent(new Event('change', { bubbles: true }));
  }
  function choose(selector) {
    const radio = document.querySelector(selector);
    assert.ok(radio, `missing radio ${selector}`);
    radio.click();
  }
  const nav = page => document.querySelector(`.rail [data-page="${page}"]`).click();
  async function answer(confirm = true, value) {
    const modal = await waitFor(() => document.querySelector('.modal'), 'modal');
    if (value != null) modal.querySelector('input').value = value;
    modal.querySelector(`[data-modal="${confirm ? 'confirm' : 'cancel'}"]`).click();
    await sleep(0);
  }
  async function analyzeAndCheck(expectedAction) {
    const before = requests.length;
    const out = await app.analyze();
    assert.ok(out, `analysis failed: ${$('banner').textContent}`);
    const sent = requests.slice(before).find(item => item.url === '/api/analyze').body;
    assert.deepEqual(out, direct(sent));
    assert.equal(Object.hasOwn(sent, 'workbench_name'), false);
    if (expectedAction) assert.equal(out.action, expectedAction);
    assert.equal($('status').textContent, 'تحلیل به‌روز');
    return { out, sent };
  }

  function fillSite() {
    nav('site');
    set('f-volume_m3', '311040');
    set('f-thickness_m', '30');
    set('f-screen_m', '30');
    set('f-injection_c', '25');
    set('f-ambient_c', '15');
    set('f-exposure_days', '180');
    set('f-caq_j_m3_k', '2.5e6');
    set('f-darcy_m_year', '0');
    set('f-balance_ratio', '1');
  }
  function fillCriteria() {
    nav('criteria');
    set('f-series_id', 'demo-a');
    set('f-criteria', '10yr thermal breakthrough <= 1.5 K; drawdown <= 8 m');
    set('f-metric_name', 'breakthrough_dT');
    set('f-metric_unit', 'K');
    set('f-pass_if', 'lte');
    set('f-metric_limit', '1.5');
    set('f-horizon_years', '10');
  }

  await t.test('boots an RTL app from the engine template with no sample loader', async () => {
    assert.equal(document.documentElement.dir, 'rtl');
    assert.equal($('sample'), null);
    assert.match($('engine-version').textContent, /BCOS v5\.4/);
    assert.equal($('status').textContent, 'تحلیل اجرا نشده');
    const template = py('engine.EMPTY_TEMPLATE');
    for (const key of ['goal', 'series_id', 'model_version', 'assume_local_thermal_order']) assert.equal(state.project[key], template[key]);
    assert.match($('decision').textContent, /هنوز تحلیلی اجرا نشده/);
    assert.ok(JSON.parse(dom.window.localStorage.getItem('ates-bcos-workbench/v5.4')).active);
  });

  await t.test('missing required site data blocks analysis next to the field', async () => {
    const before = requests.length;
    assert.equal(await app.analyze(), null);
    assert.equal(requests.length, before, 'no request should reach the engine');
    assert.equal(state.page, 'site');
    assert.equal($('f-thickness_m').getAttribute('aria-invalid'), 'true');
    assert.match($('f-thickness_m-err').textContent, /ضخامت/);
    set('f-thickness_m', 'abc');
    assert.equal(state.project.thickness_m, undefined);
    assert.match($('f-thickness_m-err').textContent, /عدد معتبر/);
    set('f-thickness_m', '۳۰');
    assert.equal(state.project.thickness_m, 30);
  });

  await t.test('listed layouts: first test matches advise() and the hero shows the slot', async () => {
    fillSite();
    nav('goal');
    choose('[data-key="goal"][value="first_acceptable"]');
    choose('[data-layout-mode="simple"]');
    set('f-layout_options_m', '130, 135, 140, 145, 150, 155, 160');
    fillCriteria();
    nav('decision');
    const { out } = await analyzeAndCheck();
    assert.equal(out.version, '5.4-bcos');
    assert.ok(out.next_distance_m != null);
    assert.match($('decision').textContent, /اجرای ۱/);
    assert.ok($('decision').textContent.includes(String(out.next_distance_m)));
    nav('site');
    assert.match($('site-readout').textContent, /شعاع حرارتی/);
    assert.match($('site-insight').textContent, /کدام داده را اول تکمیل کنم/);
    nav('compare');
    assert.equal($('stage3').rows.length, out.stage3.length);
    assert.ok(document.querySelector('#map svg .point'));
  });

  await t.test('record a pass from the engine suggestion, then stamp with the engine', async () => {
    nav('decision');
    const slot = state.analysis.data.batch_plan[0];
    [...$('decision').querySelectorAll('button')].find(b => b.textContent.includes('ثبت نتیجه اجرای ۱')).click();
    assert.equal(state.page, 'runs');
    assert.equal($('r-distance_m').value, String(slot.distance_m));
    choose('[data-run="thermal"][value="pass"]');
    choose('[data-run="hydraulic"][value="pass"]');
    set('r-note', 'model run A1');
    await app.testHooks.saveRun(true);
    assert.equal(state.project.runs.length, 1);
    assert.equal(state.project.runs[0].note, 'model run A1');
    assert.equal(state.page, 'decision');
    const out = state.analysis.data;
    assert.deepEqual(out, direct(state.analysis.payload));
    assert.equal(Object.hasOwn(state.analysis.payload.runs[0], 'note'), false);
    assert.equal(out.action, 'stop_goal_met_with_advisories');
    assert.equal(out.batch_plan.length, 0);
    assert.match($('decision').textContent, /آزمون فاصله تازه‌ای پیشنهاد نمی‌شود/);
    assert.match($('decision').textContent, /بدون مهر اثرانگشت/);

    nav('runs');
    const full = app.enginePayload(state.project, true);
    $('stamp-runs').click();
    await answer(true);
    await waitFor(() => state.project.runs[0].context_fingerprint, 'stamp');
    const stamped = py(`(lambda D: engine.stamp_project_dict(D, engine.advise(D)))($DATA)`, full);
    assert.deepEqual(app.enginePayload(state.project, true), { ...stamped, workbench_name: state.project.workbench_name });
    assert.equal(state.project.runs[0].note, 'model run A1');
    assert.deepEqual(state.analysis.data, direct(app.enginePayload()));
    assert.equal(state.analysis.data.action, 'stop_goal_met');
    assert.match($('history').textContent, /مهرشده/);
  });

  await t.test('editing physics after stamping quarantines the run, as the engine decides', async () => {
    nav('site');
    set('f-thickness_m', '31');
    assert.equal($('status').textContent, 'نیازمند تحلیل مجدد');
    const { out } = await analyzeAndCheck();
    assert.equal(out.comparability.non_comparable_runs.length, 1);
    nav('runs');
    assert.match($('history').textContent, /کنار گذاشته/);
    nav('evidence');
    assert.match($('evidence').textContent, /اجراهای کنارگذاشته/);
    assert.match($('evidence').textContent, /تغییر کرده/);
    nav('site');
    set('f-thickness_m', '30');
    await analyzeAndCheck('stop_goal_met');
  });

  await t.test('quantitative evidence and contradictions are judged by the engine only', async () => {
    nav('runs');
    set('r-distance_m', '150');
    set('r-metric_value', '2.1');
    await app.testHooks.saveRun(false);
    const { out } = await analyzeAndCheck();
    const row = out.stage3.find(item => item.distance_m === 150);
    assert.equal(row.metric_value, 2.1);
    assert.ok(row.signed_margin < 0);

    set('r-distance_m', '145');
    choose('[data-run="thermal"][value="pass"]');
    set('r-metric_value', '9');
    await app.testHooks.saveRun(false);
    assert.equal(await app.analyze(), null);
    assert.match($('banner').textContent, /هم‌خوان نیست/);
    assert.equal(state.page, 'runs');
    const index = state.project.runs.length - 1;
    document.querySelector(`[data-run-delete="${index}"]`).click();
    await answer(true);
    await waitFor(() => state.project.runs.length === index, 'delete');
    await analyzeAndCheck();
  });

  async function newSeries(id) {
    const pending = app.testHooks.menuAction('new-series');
    await answer(true, id);
    await pending;
  }
  function mark(row, prop) {
    const control = document.querySelector(`[data-layout-row="${row}"][data-layout-prop="${prop}"]`);
    control.id = `layout-${row}-${prop}`;
    return control.id;
  }

  await t.test('structured corridors with a two-slot batch plan', async () => {
    await newSeries('corr-b');
    assert.equal(state.project.series_id, 'corr-b');
    assert.equal(state.project.runs.length, 0);
    assert.equal(state.project.baseline_context_fingerprint, undefined);
    nav('goal');
    choose('[data-layout-mode="structured"]');
    for (const [id, corridor, distance] of [['NS-140', 'NS', '140'], ['EW-140', 'EW', '140'], ['NS-160', '', '160']]) {
      document.querySelector('[data-layout-add]').click();
      const row = state.project.layouts.length - 1;
      set(mark(row, 'layout_id'), id);
      if (corridor) set(mark(row, 'corridor_id'), corridor);
      set(mark(row, 'distance_m'), distance);
    }
    choose('[data-key="batch_size"][value="2"]');
    nav('decision');
    const { out, sent } = await analyzeAndCheck();
    assert.equal(sent.layouts.length, 3);
    assert.equal(out.batch_plan.length, 2);
    assert.match($('decision').textContent, /اجرای ۲/);
    nav('compare');
    const lanes = [...document.querySelectorAll('#map .lane-label')].map(node => node.textContent);
    assert.ok(lanes.includes('corridor NS') && lanes.includes('corridor EW'));
  });

  await t.test('envelope veto, Thiem pre-check and continuous cold start are surfaced', async () => {
    nav('site');
    set('f-medium', 'fractured');
    const veto = (await analyzeAndCheck('site_review_first')).out;
    assert.ok(veto.L2.envelope_vetoes.length);
    nav('decision');
    assert.match($('decision').textContent, /مانع سخت پوشش مدل/);
    assert.match($('decision').textContent, /شکاف‌دار/);

    nav('site');
    set('f-medium', 'porous');
    set('f-kh_m_day', '10');
    set('f-drawdown_limit_m', '3');
    nav('goal');
    choose('[data-layout-mode="continuous"]');
    const { out } = await analyzeAndCheck('cold_start_shortlist');
    assert.equal(out.hydraulic_feasibility, 'exceeds_limit_est');
    nav('decision');
    assert.match($('decision').textContent, /مرجع فیزیکی، نه محل تأییدشده چاه/);
    assert.match($('decision').textContent, /Thiem/);
    nav('compare');
    assert.match($('proxy-charts').textContent, /افت برآوردی Thiem/);
  });

  await t.test('re-threshold and stamp delegates to the engine', async () => {
    await newSeries('rt-c');
    nav('goal');
    choose('[data-layout-mode="simple"]');
    set('f-layout_options_m', '140, 150, 160');
    nav('runs');
    set('r-distance_m', '160');
    set('r-metric_value', '1.2');
    set('r-drawdown_m', '2');
    choose('[data-run="hydraulic"][value="pass"]');
    await app.testHooks.saveRun(false);
    await analyzeAndCheck();
    const stamping = app.testHooks.stamp();
    await answer(true);
    await stamping;
    assert.ok(state.project.baseline_context_fingerprint);
    nav('criteria');
    set('f-metric_limit', '1.0');
    const quarantined = (await analyzeAndCheck()).out;
    assert.equal(quarantined.comparability.non_comparable_runs.length, 1);
    assert.equal(quarantined.comparability.non_comparable_runs[0].can_reevaluate_from_raw, true);
    const before = app.enginePayload(state.project, true);
    const rethresholding = app.testHooks.rethreshold();
    await answer(true);
    await rethresholding;
    const [project, analysis] = py('list(engine.rethreshold_and_stamp_project_dict($DATA))', before);
    assert.deepEqual(app.enginePayload(state.project, true), { ...project, workbench_name: state.project.workbench_name });
    assert.deepEqual(state.analysis.data, analysis);
    assert.equal(analysis.comparability.non_comparable_runs.length, 0);
    assert.match(analysis.stage3.find(row => row.distance_m === 160).run_evidence, /^fail\(thermal/);
  });

  await t.test('JSON export/import round-trips the project and notes', async () => {
    await app.testHooks.menuAction('export-project');
    assert.match(downloaded.name, /\.project\.json$/);
    const saved = JSON.parse(await downloaded.blob.text());
    assert.equal(saved.series_id, 'rt-c');
    imported = { name: 'site-x.json', text: JSON.stringify({ ...saved, workbench_notes: 'یادداشت آزمون' }) };
    const count = Object.keys(state.library.projects).length;
    $('file').dispatchEvent(new Event('change'));
    await waitFor(() => Object.keys(state.library.projects).length === count + 1, 'import');
    assert.equal(state.project.workbench_notes, 'یادداشت آزمون');
    await analyzeAndCheck();
    await app.testHooks.menuAction('export-analysis');
    assert.match(downloaded.name, /\.analysis\.json$/);
    assert.deepEqual(JSON.parse(await downloaded.blob.text()), state.analysis.data);
    imported = { name: 'bad.json', text: '[1, 2]' };
    $('file').dispatchEvent(new Event('change'));
    await waitFor(() => /فایل باز نشد/.test($('banner').textContent), 'import error');
  });

  await t.test('autosave persists the active project and its notes locally', async () => {
    await sleep(450);
    const library = JSON.parse(dom.window.localStorage.getItem('ates-bcos-workbench/v5.4'));
    const active = library.projects[library.active].project;
    assert.equal(active.workbench_notes, 'یادداشت آزمون');
    assert.deepEqual(active.runs, state.project.runs);
    assert.match($('save-state').textContent, /ذخیره محلی/);
  });

  await t.test('editing a stamped run preserves stamp on note-only edit and strips stamp on evidence edit', async () => {
    nav('runs');
    const origFp = state.project.runs[0].context_fingerprint;
    assert.ok(origFp, 'expected stamped run from rethreshold step');
    document.querySelector('[data-run-edit="0"]').click();
    set('r-note', 'یادداشت بدون تغییر شواهد');
    await app.testHooks.saveRun(false);
    assert.equal(state.project.runs[0].context_fingerprint, origFp);

    document.querySelector('[data-run-edit="0"]').click();
    set('r-metric_value', '1.15');
    await app.testHooks.saveRun(false);
    assert.equal(state.project.runs[0].context_fingerprint, undefined);
    assert.equal(state.project.runs[0].physics_fingerprint, undefined);
    assert.equal(state.project.runs[0].criteria_fingerprint, undefined);
  });

  await t.test('deleting an earlier run shifts active editingRun index safely', async () => {
    nav('runs');
    set('r-distance_m', '150');
    set('r-metric_value', '1.3');
    choose('[data-run="hydraulic"][value="pass"]');
    await app.testHooks.saveRun(false);
    assert.equal(state.project.runs.length, 2);

    document.querySelector('[data-run-edit="1"]').click();
    assert.equal(state.editingRun, 1);
    document.querySelector('[data-run-delete="0"]').click();
    await answer(true);
    await waitFor(() => state.project.runs.length === 1, 'delete earlier run');
    assert.equal(state.editingRun, 0);

    set('r-note', 'ویرایش سالم پس از حذف');
    await app.testHooks.saveRun(false);
    assert.equal(state.project.runs.length, 1);
    assert.equal(state.project.runs[0].distance_m, 150);
    assert.equal(state.project.runs[0].note, 'ویرایش سالم پس از حذف');
  });

  await t.test('complete v5.4 Persian vocabulary covers all step actions, limiting factors and dynamic messages', async () => {
    const vocab = await import('./vocab.mjs');
    const ui = await import('./ui.mjs');
    for (const code of [
      'test_wider', 'test_wider_near_limit', 'jump_wider_large_deficit', 'jump_wider_escalated',
      'test_shorter_near_limit', 'probe_shorter_large_margin', 'probe_shorter_continuous',
      'probe_shorter_midpoint', 'test_shorter_alternative_corridor',
    ]) {
      assert.ok(vocab.actions[code], `missing action ${code}`);
    }
    for (const lim of ['calibrated_thiem_relief_insufficient', 'tight_simulation_only', 'tight_data_needed']) {
      assert.ok(vocab.limiting[lim], `missing limiting ${lim}`);
    }
    assert.ok(vocab.translateMeasurement('Specify planned well screen length screen_m (>= 0.05 m); partial penetration widens R_th and increases drawdown.'));
    assert.match(vocab.translateMeasurement('Specify ambient_c (holding known injection_c=25 C fixed) to verify contrast and buoyancy.'), /25/);
    assert.match(vocab.translateWhatChanges('Lower grid_step_m to test 160 m directly or relax cap.'), /160/);
    assert.ok(vocab.message('minor_grid_jitter_smoothed(120m->130m,dm=-0.007)'));
    assert.equal(ui.translateEngineError("runs[0]: corridor_id 'EW' contradicts layout 'NS-140' corridor 'NS'").key, '@runs');
  });
});
