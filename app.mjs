import { $, FIELDS, PAGE_OF, ask, h, kindOf, parseNumber, toast, translateEngineError } from './ui.mjs';
import { historyTable, renderForm, runFields } from './forms.mjs';
import { contextChips, renderCompare, renderDecision, renderEvidence, renderSiteInsight, renderTechnical } from './views.mjs';
import { fa } from './vocab.mjs';

const STORE_KEY = 'ates-bcos-workbench/v5.4';
const UI_KEYS = new Set(['workbench_name', 'workbench_notes']);
const RUN_UI_KEYS = new Set(['note', 'recorded_at']);
const PAGES = ['decision', 'compare', 'evidence', 'site', 'goal', 'criteria', 'runs', 'technical'];
const RUN_DEFAULT = { quality: 'checked', thermal: 'unknown', hydraulic: 'unknown', thermal_fail_cause: 'unknown' };

const state = {
  engine: null,
  library: { active: null, projects: {} },
  project: {},
  revision: 0,
  analysis: null,
  page: 'decision',
  errors: new Map(),
  drafts: new Map(),
  volumeMode: 'volume',
  layoutMode: 'continuous',
  runDraft: { ...RUN_DEFAULT },
  runErrors: new Map(),
  editingRun: null,
  selected: null,
  busy: false,
  storage: true,
};

const clone = value => JSON.parse(JSON.stringify(value));
const isFresh = () => !!state.analysis && state.analysis.revision === state.revision;

function storage() {
  try { return globalThis.localStorage ?? null; } catch { return null; }
}

function saveLibrary() {
  const id = state.library.active;
  if (id) {
    state.library.projects[id] = {
      name: state.project.workbench_name || state.library.projects[id]?.name || 'پروژه',
      updated: Date.now(),
      project: state.project,
    };
  }
  const store = storage();
  try {
    store?.setItem(STORE_KEY, JSON.stringify(state.library));
    state.storage = !!store;
  } catch {
    state.storage = false;
  }
  const label = $('save-state');
  if (state.storage) {
    const time = new Intl.DateTimeFormat('fa-IR', { hour: '2-digit', minute: '2-digit' }).format(new Date());
    label.textContent = `ذخیره محلی · ${time}`;
    label.dataset.tone = 'ok';
  } else {
    label.textContent = 'ذخیره محلی در دسترس نیست — فایل پروژه بگیرید';
    label.dataset.tone = 'warn';
  }
}

let saveTimer;
function scheduleSave() {
  $('save-state').textContent = 'در حال ذخیره…';
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveLibrary, 350);
  saveTimer.unref?.();
}

function loadLibrary() {
  try {
    const raw = storage()?.getItem(STORE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === 'object' && parsed.projects && typeof parsed.projects === 'object') state.library = parsed;
    }
  } catch {
    state.library = { active: null, projects: {} };
  }
}

function newId() {
  return `p${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;
}

function template() {
  return clone(state.engine?.template ?? { medium: 'unknown', runs: [], layout_options_m: [] });
}

function addProject(project, name) {
  const id = newId();
  project.workbench_name = name;
  state.library.projects[id] = { name, updated: Date.now(), project };
  openProject(id);
}

function openProject(id) {
  const entry = state.library.projects[id];
  if (!entry) return;
  state.library.active = id;
  state.project = entry.project;
  state.project.runs ??= [];
  state.analysis = null;
  state.errors.clear();
  state.drafts.clear();
  state.runErrors.clear();
  state.editingRun = null;
  state.runDraft = { ...RUN_DEFAULT };
  state.selected = null;
  state.volumeMode = state.project.volume_m3 == null && (state.project.flow_m3_s != null || state.project.injection_days != null) ? 'flow' : 'volume';
  state.layoutMode = state.project.layouts?.length ? 'structured' : state.project.layout_options_m?.length ? 'simple' : 'continuous';
  state.revision++;
  saveLibrary();
  renderProjectSelect();
  refresh();
}

function renderProjectSelect() {
  const select = $('project-select');
  const entries = Object.entries(state.library.projects).sort((p, q) => q[1].updated - p[1].updated);
  select.replaceChildren(...entries.map(([id, entry]) => h('option', { value: id, selected: id === state.library.active }, entry.name)));
}

function touch() {
  state.revision++;
  scheduleSave();
  renderChrome();
}

export function enginePayload(source = state.project, keepUi = false) {
  const out = {};
  for (const [key, value] of Object.entries(source)) {
    if (!keepUi && UI_KEYS.has(key)) continue;
    if (value == null || value === '') continue;
    if (key === 'runs') {
      out.runs = value.map(run => Object.fromEntries(Object.entries(run)
        .filter(([runKey, runValue]) => (keepUi || !RUN_UI_KEYS.has(runKey)) && runValue != null && runValue !== '')));
    } else if (key === 'layouts') {
      if (value.length) out.layouts = value.map(row => Object.fromEntries(Object.entries(row).filter(([, v]) => v != null && v !== '')));
    } else {
      out[key] = value;
    }
  }
  return out;
}

function pageForKey(key) {
  return PAGE_OF[key] ?? (key === 'decision_max_m' ? 'goal' : 'site');
}

function validate() {
  const p = state.project;
  const issues = [];
  for (const [key, message] of state.errors) {
    if (state.drafts.has(key)) issues.push([key, message]);
  }
  const add = (key, message) => {
    if (!issues.some(([k]) => k === key)) issues.push([key, message]);
  };
  if (p.thickness_m == null) add('thickness_m', 'ضخامت آبخوان لازم است.');
  if (state.volumeMode === 'volume' && p.volume_m3 == null) add('volume_m3', 'حجم تزریق فصلی لازم است.');
  if (state.volumeMode === 'flow') {
    if (p.flow_m3_s == null) add('flow_m3_s', 'دبی تزریق لازم است.');
    if (p.injection_days == null) add('injection_days', 'روزهای تزریق لازم است.');
  }
  if (p.screen_m != null && p.thickness_m != null && p.screen_m > p.thickness_m) add('screen_m', 'طول اسکرین نمی‌تواند از ضخامت آبخوان بیشتر باشد.');
  if ((p.goal ?? 'first_acceptable') === 'meet_spacing_goal' && p.decision_max_m == null) add('decision_max_m', 'برای این هدف، سقف فاصله هدف لازم است.');
  if ((p.pass_if ? 1 : 0) + (p.metric_limit != null ? 1 : 0) === 1) add(p.pass_if ? 'metric_limit' : 'pass_if', 'حد شاخص و شرط پاس باید با هم تعریف شوند.');
  if (p.runs?.length) {
    if (!String(p.series_id ?? '').trim()) add('series_id', 'با وجود اجرای ثبت‌شده، شناسه سری لازم است.');
    if (!String(p.criteria ?? '').trim()) add('criteria', 'با وجود اجرای ثبت‌شده، متن معیار پذیرش لازم است.');
  }
  if (state.layoutMode === 'structured') {
    const rows = p.layouts ?? [];
    const ids = rows.map(row => String(row.layout_id ?? '').trim());
    if (!rows.length) add('@layouts', 'دست‌کم یک چیدمان تعریف کنید یا حالت دیگری را انتخاب کنید.');
    else if (ids.some(id => !id)) add('@layouts', 'شناسه همه چیدمان‌ها را وارد کنید.');
    else if (new Set(ids).size !== ids.length) add('@layouts', 'شناسه چیدمان‌ها باید یکتا باشد.');
    else if (rows.some(row => !Number.isFinite(row.distance_m) || row.distance_m < 0.001)) add('@layouts', 'فاصله همه چیدمان‌ها باید عدد مثبت معتبر باشد.');
  }
  if (state.layoutMode === 'simple' && !(p.layout_options_m ?? []).length) add('@layouts', 'دست‌کم یک فاصله وارد کنید یا جست‌وجوی پیوسته را انتخاب کنید.');
  return issues;
}

function setError(key, message) {
  if (message) state.errors.set(key, message);
  else state.errors.delete(key);
  const box = key === '@layouts' ? $('f-layouts-err') : $(`f-${key}-err`);
  if (box) {
    box.textContent = message ?? '';
    box.hidden = !message;
    box.closest('.field')?.classList.toggle('has-error', !!message);
  }
  const control = key === '@layouts' ? null : $(`f-${key}`);
  if (control && control.tagName !== 'DIV') {
    if (message) control.setAttribute('aria-invalid', 'true');
    else control.removeAttribute('aria-invalid');
  }
}

function banner(content, tone = 'bad') {
  const box = $('banner');
  box.replaceChildren();
  if (!content) {
    box.hidden = true;
    return;
  }
  box.dataset.tone = tone;
  box.append(...[content].flat());
  box.hidden = false;
}

function showIssues(issues) {
  for (const [key, message] of issues) setError(key, message);
  const [firstKey] = issues[0];
  const page = pageForKey(firstKey);
  banner([h('strong', null, `${fa(issues.length)} مورد پیش از تحلیل باید اصلاح شود. `),
    h('ul', null, issues.map(([key, message]) => h('li', null,
      h('button', { type: 'button', class: 'link', onclick: () => focusField(key) }, message))))]);
  go(page);
  focusField(firstKey, false);
}

function focusField(key, navigate = true) {
  const page = pageForKey(key);
  if (navigate && state.page !== page) go(page);
  const control = key === '@layouts' ? document.querySelector('[data-layout-mode]:checked') : key === '@runs' ? $('history') : $(`f-${key}`);
  const target = control?.matches?.('div') ? control.querySelector('input') : control;
  target?.focus?.();
  target?.scrollIntoView?.({ block: 'center', behavior: 'smooth' });
}

async function api(path, body) {
  let response;
  try {
    response = await fetch(path, body === undefined ? {} : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error('اتصال به موتور محلی برقرار نیست. برنامه را با npm start اجرا و از همان نشانی باز کنید.');
  }
  if (!(response.headers.get('content-type') ?? '').includes('application/json')) throw new Error('پاسخ موتور قابل خواندن نیست.');
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error ?? `خطای موتور (${response.status})`);
    error.engine = response.status === 422;
    throw error;
  }
  return data;
}

function showEngineError(error) {
  if (!error.engine) {
    banner([h('strong', null, 'خطا: '), error.message]);
    setStatus('خطا', 'bad');
    return;
  }
  const { key, message } = translateEngineError(error.message);
  if (key) setError(key, message);
  banner([h('strong', null, 'موتور ورودی را نپذیرفت: '), message, ' ',
    key ? h('button', { type: 'button', class: 'link', onclick: () => focusField(key) }, 'رفتن به محل خطا') : null,
    h('small', { class: 'raw-code', dir: 'ltr' }, error.message)]);
  setStatus('خطای ورودی', 'bad');
  if (key) {
    go(pageForKey(key));
    focusField(key, false);
  }
}

function setStatus(text, tone) {
  const pill = $('status');
  pill.textContent = text;
  pill.dataset.tone = tone;
}

export async function analyze() {
  if (state.busy) return null;
  const issues = validate();
  if (issues.length) {
    showIssues(issues);
    setStatus('ورودی ناقص', 'bad');
    return null;
  }
  const payload = enginePayload();
  const revision = state.revision;
  state.busy = true;
  setStatus('در حال تحلیل…', 'info');
  $('analyze').disabled = true;
  try {
    const data = await api('/api/analyze', payload);
    state.analysis = { revision, data, payload };
    banner(null);
    for (const key of [...state.errors.keys()]) if (!state.drafts.has(key)) setError(key, null);
    render();
    if (state.page !== 'decision') toast('تحلیل به‌روز شد. اقدام بعدی در بخش «اقدام بعدی» است.');
    return data;
  } catch (error) {
    showEngineError(error);
    return null;
  } finally {
    state.busy = false;
    $('analyze').disabled = false;
    renderChrome();
  }
}

async function engineOp(path, title, body) {
  if (!state.project.runs?.length) {
    toast('هنوز اجرایی برای مهر ثبت نشده است.', 'warn');
    return;
  }
  const issues = validate();
  if (issues.length) {
    showIssues(issues);
    return;
  }
  if (!await ask({ title, body, confirm: 'ادامه' })) return;
  try {
    const result = await api(path, enginePayload(state.project, true));
    const entryName = state.project.workbench_name;
    state.project = { ...result.project, workbench_name: entryName };
    state.revision++;
    state.analysis = { revision: state.revision, data: result.analysis, payload: enginePayload() };
    saveLibrary();
    banner(null);
    render();
    toast('عملیات موتور انجام و تحلیل به‌روز شد.');
  } catch (error) {
    showEngineError(error);
  }
}

const stamp = () => engineOp('/api/stamp', 'مهر شرایط فعلی روی اجراها',
  'موتور اثرانگشت شرایط فعلی را روی اجراهای قابل‌مقایسه بدون مهر می‌نشاند و مبنای پروژه را ثبت می‌کند. فقط وقتی ادامه دهید که این اجراها واقعاً با همین ورودی‌ها و معیارها انجام شده‌اند.');
const rethreshold = () => engineOp('/api/rethreshold', 'ارزیابی مجدد از داده خام و مهر',
  'موتور اجراهایی را که فیزیک و متن معیارشان یکسان است و فقط آستانه عددی‌شان تغییر کرده، از مقدار خام دوباره داوری و سپس مهر می‌کند. متن معیار هیچ اجرایی بازنویسی نمی‌شود.');

function go(page) {
  if (!PAGES.includes(page)) return;
  state.page = page;
  for (const name of PAGES) $(`page-${name}`).hidden = name !== page;
  for (const button of document.querySelectorAll('.rail [data-page]')) {
    if (button.dataset.page === page) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  }
  render();
  $('main').scrollTop = 0;
}

function prefill(slot) {
  state.editingRun = null;
  state.runErrors.clear();
  const explicit = slot.layout_id && !/^(dist:|shortlist:|preferred:)|:dist:/.test(slot.layout_id);
  state.runDraft = {
    ...RUN_DEFAULT,
    distance_m: slot.distance_m,
    layout_id: explicit ? slot.layout_id : '',
    corridor_id: !explicit && slot.corridor_id && slot.corridor_id !== 'default' ? slot.corridor_id : '',
  };
  go('runs');
  $('r-quality')?.querySelector('input:checked')?.focus();
}

function viewCtx() {
  const a = state.analysis?.data ?? null;
  return {
    a, payload: state.analysis?.payload ?? enginePayload(), stale: !!a && !isFresh(), engine: state.engine,
    project: state.project, selected: state.selected, analyze, go, prefill, stamp, rethreshold, focusField,
    select: key => { state.selected = key; render(); },
    exportProject, exportAnalysis,
  };
}

function formCtx() {
  return {
    project: state.project, errors: state.errors, drafts: state.drafts, volumeMode: state.volumeMode, layoutMode: state.layoutMode,
    runDraft: state.runDraft, runErrors: state.runErrors, editingRun: state.editingRun, fresh: isFresh() ? state.analysis.data : null,
  };
}

function render() {
  renderChrome();
  const page = state.page;
  const ctx = viewCtx();
  if (page === 'decision') {
    $('decision-context').replaceChildren(...contextChips(state.project, ctx.a).filter(Boolean));
    $('decision').replaceChildren();
    renderDecision($('decision'), ctx);
  } else if (page === 'compare') {
    renderCompare(ctx);
  } else if (page === 'evidence') {
    $('evidence').replaceChildren();
    renderEvidence($('evidence'), ctx);
  } else if (['site', 'goal', 'criteria'].includes(page)) {
    const root = $(`${page}-form`);
    root.replaceChildren();
    renderForm(root, page, formCtx());
    if (page === 'site') {
      $('site-readout').replaceChildren();
      $('site-insight').replaceChildren();
      renderSiteInsight($('site-readout'), $('site-insight'), ctx);
    }
  } else if (page === 'runs') {
    renderRuns();
  } else if (page === 'technical') {
    $('technical').replaceChildren();
    renderTechnical($('technical'), ctx);
  }
}

function renderRuns() {
  const ctx = formCtx();
  const editing = state.editingRun != null;
  $('run-title').textContent = editing ? `ویرایش اجرای ${fa(state.editingRun + 1)}` : 'ثبت نتیجه اجرا';
  $('cancel-edit').hidden = !editing;
  $('save-run').textContent = editing ? 'ذخیره تغییرات' : 'ثبت اجرا';
  $('run-fields').replaceChildren(runFields(ctx));
  const suggest = $('run-suggest');
  suggest.replaceChildren();
  const slots = isFresh() ? state.analysis.data.batch_plan ?? [] : [];
  if (slots.length && !editing) {
    suggest.append(h('span', { class: 'muted' }, 'پیشنهاد موتور:'),
      ...slots.map(slot => h('button', { type: 'button', class: 'chip-button', onclick: () => prefill(slot) },
        `اجرای ${fa(slot.slot)}: `, h('bdi', { dir: 'ltr' }, `${slot.distance_m} m`))));
  }
  $('history').replaceChildren(historyTable(ctx));
  const runs = state.project.runs ?? [];
  const unstamped = runs.filter(run => !(run.context_fingerprint || (run.physics_fingerprint && run.criteria_fingerprint))).length;
  const currentFp = isFresh() ? state.analysis.data.comparability?.context_fingerprint : null;
  const baselineNeedsStamp = runs.length > 0 && (!state.project.baseline_context_fingerprint || (currentFp && state.project.baseline_context_fingerprint !== currentFp));
  $('stamp-runs').disabled = !unstamped && !baselineNeedsStamp;
  $('stamp-runs').textContent = unstamped ? `مهر شرایط فعلی (${fa(unstamped)})` : (baselineNeedsStamp ? 'ثبت مهر مبنای پروژه' : 'همه اجراها مهر دارند');
}

function renderChrome() {
  const fresh = isFresh();
  if (!state.busy) {
    if (!state.analysis) setStatus('تحلیل اجرا نشده', 'neutral');
    else if (fresh) setStatus('تحلیل به‌روز', 'ok');
    else setStatus('نیازمند تحلیل مجدد', 'warn');
  }
  const p = state.project;
  const runs = p.runs?.length ?? 0;
  $('run-count').textContent = fa(runs);
  const flag = (id, on, title) => {
    const el = $(id);
    el.hidden = !on;
    el.textContent = on ? '!' : '';
    el.title = title;
  };
  const volumeMissing = state.volumeMode === 'volume' ? p.volume_m3 == null : (p.flow_m3_s == null || p.injection_days == null);
  flag('flag-site', p.thickness_m == null || volumeMissing, 'داده لازم سایت ناقص است');
  flag('flag-goal', ((p.goal ?? 'first_acceptable') === 'meet_spacing_goal' && p.decision_max_m == null) || state.errors.has('@layouts'), 'هدف یا چیدمان نیاز به اصلاح دارد');
  flag('flag-criteria', runs > 0 && (!p.series_id || !p.criteria), 'معیار یا شناسه سری لازم است');
  const version = state.analysis?.data?.version;
  $('engine-version').textContent = version ? `BCOS ${version}` : (state.engine?.title?.match(/BCOS v[\d.]+/)?.[0] ?? 'BCOS');
  $('export-analysis').disabled = !fresh;
}

function commitNumber(key, raw, final) {
  const spec = FIELDS[key];
  const parsed = parseNumber(raw);
  let message = null;
  if (parsed.empty) {
    delete state.project[key];
    state.drafts.delete(key);
  } else if (parsed.error) {
    message = parsed.error;
  } else if (parsed.value < spec.min || parsed.value > spec.max) {
    message = `بازه مجاز: ${spec.min} تا ${spec.max}`;
  } else {
    state.project[key] = parsed.value;
    state.drafts.delete(key);
  }
  if (message) {
    delete state.project[key];
    state.drafts.set(key, raw);
    state.errors.set(key, message);
    if (final) setError(key, message);
  } else {
    setError(key, null);
  }
  touch();
}

function onFormInput(event) {
  const el = event.target;
  if (el.dataset.volumeMode) {
    if (event.type !== 'change') return;
    state.volumeMode = el.dataset.volumeMode;
    const drop = state.volumeMode === 'volume' ? ['flow_m3_s', 'injection_days', 'load_factor'] : ['volume_m3'];
    for (const key of drop) {
      delete state.project[key];
      state.drafts.delete(key);
      state.errors.delete(key);
    }
    touch();
    render();
    return;
  }
  if (el.dataset.layoutMode) {
    if (event.type !== 'change') return;
    state.layoutMode = el.dataset.layoutMode;
    state.drafts.delete('@layouts');
    if (state.layoutMode === 'structured') {
      delete state.project.layout_options_m;
      state.project.layouts ??= [];
    } else {
      delete state.project.layouts;
      state.project.layout_options_m = state.layoutMode === 'simple' ? (state.project.layout_options_m ?? []) : [];
    }
    setError('@layouts', null);
    touch();
    render();
    return;
  }
  if (el.dataset.layoutList) {
    const tokens = el.value.split(/[,،;\s]+/).filter(Boolean);
    const values = tokens.map(parseNumber);
    if (values.some(item => item.error || item.empty || item.value < 0.001 || item.value > 1e9)) {
      state.drafts.set('@layouts', el.value);
      if (event.type === 'change') setError('@layouts', 'فاصله‌ها را با ویرگول جدا و فقط عدد مثبت وارد کنید.');
      state.errors.set('@layouts', 'فاصله‌ها را با ویرگول جدا و فقط عدد مثبت وارد کنید.');
      state.project.layout_options_m = [];
    } else {
      state.drafts.delete('@layouts');
      setError('@layouts', null);
      state.project.layout_options_m = values.map(item => item.value);
    }
    touch();
    if (event.type === 'change') render();
    return;
  }
  if (el.dataset.layoutRow != null) {
    const row = state.project.layouts[Number(el.dataset.layoutRow)];
    const prop = el.dataset.layoutProp;
    if (prop === 'distance_m') {
      const parsed = parseNumber(el.value);
      row.distance_m = parsed.value ?? (parsed.empty ? undefined : NaN);
    } else {
      row[prop] = el.value.trim();
    }
    if (event.type === 'change') setError('@layouts', null);
    touch();
    return;
  }
  const key = el.dataset.key;
  if (!key) return;
  const spec = FIELDS[key];
  const kind = kindOf(spec);
  if (kind === 'number') {
    commitNumber(key, el.value, event.type === 'change');
    return;
  }
  if (kind === 'bool') state.project[key] = el.checked;
  else if (kind === 'segmented') state.project[key] = Number(el.value);
  else if (kind === 'select' || kind === 'goal') {
    if (el.value === '') delete state.project[key];
    else state.project[key] = el.value;
  } else {
    const text = kind === 'textarea' ? el.value : el.value.trim();
    if (text.trim()) state.project[key] = text;
    else delete state.project[key];
  }
  setError(key, null);
  if (key === 'goal' && el.value !== 'meet_spacing_goal') {
    delete state.project.decision_max_m;
    state.drafts.delete('decision_max_m');
    state.errors.delete('decision_max_m');
  }
  if (key === 'series_id' && state.project.runs?.length && event.type === 'change') {
    toast('اجراهای قبلی با شناسه سری قبلی ثبت شده‌اند و در این سری به کار نمی‌روند.', 'warn');
  }
  touch();
  if (['goal', 'metric_unit', 'pass_if'].includes(key) && event.type === 'change') render();
}

export function buildCriteriaSummary(p = state.project) {
  const parts = [];
  if (p.horizon_years != null) parts.push(`${p.horizon_years}yr`);
  if (p.metric_limit != null && p.pass_if) {
    const op = p.pass_if === 'lte' ? '<=' : '>=';
    parts.push(`${p.metric_name || 'thermal_metric'} ${op} ${p.metric_limit}${p.metric_unit ? ` ${p.metric_unit}` : ''}`);
  } else {
    parts.push('thermal pass');
  }
  parts.push(p.drawdown_limit_m != null ? `drawdown <= ${p.drawdown_limit_m} m` : 'hydraulic pass');
  return parts.join('; ');
}

function onFormClick(event) {
  const add = event.target.closest('[data-layout-add]');
  const remove = event.target.closest('[data-layout-remove]');
  if (add) {
    state.project.layouts ??= [];
    state.project.layouts.push({ layout_id: '', distance_m: undefined });
    touch();
    render();
    document.querySelector(`[data-layout-row="${state.project.layouts.length - 1}"][data-layout-prop="layout_id"]`)?.focus();
  } else if (remove) {
    state.project.layouts.splice(Number(remove.dataset.layoutRemove), 1);
    touch();
    render();
  }
}

function onRunInput(event) {
  const el = event.target;
  if (el.dataset.runLayoutPick) {
    if (event.type !== 'change') return;
    const chosen = (state.project.layouts ?? []).find(row => row.layout_id === el.value);
    if (chosen) {
      state.runDraft.layout_id = chosen.layout_id;
      if (Number.isFinite(chosen.distance_m)) state.runDraft.distance_m = String(chosen.distance_m);
      if (chosen.corridor_id) state.runDraft.corridor_id = chosen.corridor_id;
      state.runErrors.delete('distance_m');
    } else {
      state.runDraft.layout_id = '';
    }
    renderRuns();
    return;
  }
  const key = el.dataset.run;
  if (!key) return;
  state.runDraft[key] = el.value;
  state.runErrors.delete(key);
  if (['quality', 'thermal'].includes(key)) {
    if (key === 'quality' && el.value !== 'checked') {
      Object.assign(state.runDraft, { thermal: 'unknown', hydraulic: 'unknown', thermal_fail_cause: 'unknown', metric_value: '', drawdown_m: '' });
    }
    if (key === 'thermal' && el.value !== 'fail') state.runDraft.thermal_fail_cause = 'unknown';
    renderRuns();
    document.querySelector(`[name="run-${key}"][value="${el.value}"]`)?.focus();
  }
}

function runError(key, message) {
  state.runErrors.set(key, message);
}

async function saveRun(andAnalyze) {
  const d = state.runDraft;
  const p = state.project;
  state.runErrors.clear();
  const distance = parseNumber(d.distance_m);
  if (distance.empty) runError('distance_m', 'فاصله آزموده‌شده لازم است.');
  else if (distance.error || distance.value < 0.001 || distance.value > 1e9) runError('distance_m', 'عدد مثبت معتبر وارد کنید.');
  const checked = d.quality === 'checked';
  const metric = checked ? parseNumber(d.metric_value) : { empty: true };
  const drawdown = checked ? parseNumber(d.drawdown_m) : { empty: true };
  if (metric.error || (!metric.empty && (metric.value < -1e6 || metric.value > 1e6))) runError('metric_value', 'عدد معتبر وارد کنید.');
  if (drawdown.error || (!drawdown.empty && (drawdown.value < 0 || drawdown.value > 1e4))) runError('drawdown_m', 'عددی بین 0 و 10000 وارد کنید.');
  if (state.runErrors.size) {
    renderRuns();
    $(`r-${[...state.runErrors.keys()][0]}`)?.focus();
    return;
  }
  if (!String(p.series_id ?? '').trim()) {
    banner([h('strong', null, 'شناسه سری لازم است. '), 'هر اجرا به یک سری تعلق دارد؛ ابتدا آن را در «معیار و سری» وارد کنید. ',
      h('button', { type: 'button', class: 'link', onclick: () => focusField('series_id') }, 'رفتن به شناسه سری')], 'warn');
    return;
  }
  const isEditing = state.editingRun != null;
  const previous = isEditing ? p.runs[state.editingRun] : {};
  const run = { ...previous };
  for (const key of ['layout_id', 'corridor_id', 'metric_value', 'drawdown_m', 'thermal_fail_cause', 'note']) delete run[key];
  Object.assign(run, {
    distance_m: distance.value,
    quality: d.quality,
    thermal: checked ? d.thermal : 'unknown',
    hydraulic: checked ? d.hydraulic : 'unknown',
    series_id: previous.series_id ?? p.series_id,
  });
  if (checked && d.thermal === 'fail' && d.thermal_fail_cause && d.thermal_fail_cause !== 'unknown') run.thermal_fail_cause = d.thermal_fail_cause;
  if (String(d.layout_id ?? '').trim()) run.layout_id = d.layout_id.trim();
  if (String(d.corridor_id ?? '').trim()) run.corridor_id = d.corridor_id.trim();
  if (!metric.empty) run.metric_value = metric.value;
  if (!drawdown.empty) run.drawdown_m = drawdown.value;
  if (String(d.note ?? '').trim()) run.note = d.note.trim();
  if (isEditing) {
    const evidenceKeys = ['distance_m', 'layout_id', 'corridor_id', 'quality', 'thermal', 'hydraulic', 'thermal_fail_cause', 'metric_value', 'drawdown_m'];
    const evidenceChanged = evidenceKeys.some(k => (previous[k] ?? undefined) !== (run[k] ?? undefined));
    if (evidenceChanged) {
      for (const stampKey of ['context_fingerprint', 'physics_fingerprint', 'criteria_fingerprint', 'metric_limit', 'pass_if', 'drawdown_limit_m']) {
        delete run[stampKey];
      }
    }
  }
  run.recorded_at ??= new Date().toISOString();
  if (isEditing) p.runs[state.editingRun] = run;
  else p.runs.push(run);
  const label = isEditing ? 'تغییرات اجرا ذخیره شد.' : `اجرای ${fa(p.runs.length)} ثبت شد.`;
  state.editingRun = null;
  state.runDraft = { ...RUN_DEFAULT };
  touch();
  renderRuns();
  toast(label);
  if (!String(p.criteria ?? '').trim()) {
    banner([h('strong', null, 'متن معیار پذیرش تعریف نشده است. '), 'موتور اجراها را بدون معیار ارزیابی نمی‌کند. ',
      h('button', { type: 'button', class: 'link', onclick: () => focusField('criteria') }, 'تعریف معیار')], 'warn');
    return;
  }
  if (andAnalyze) {
    const data = await analyze();
    if (data) go('decision');
  }
}

async function onHistoryClick(event) {
  const edit = event.target.closest('[data-run-edit]');
  const remove = event.target.closest('[data-run-delete]');
  if (edit) {
    const index = Number(edit.dataset.runEdit);
    const run = state.project.runs[index];
    state.editingRun = index;
    state.runErrors.clear();
    state.runDraft = {
      ...RUN_DEFAULT,
      ...Object.fromEntries(['distance_m', 'layout_id', 'corridor_id', 'quality', 'thermal', 'hydraulic', 'thermal_fail_cause', 'metric_value', 'drawdown_m', 'note']
        .map(key => [key, run[key] ?? RUN_DEFAULT[key] ?? ''])),
    };
    renderRuns();
    $('r-distance_m')?.focus();
  } else if (remove) {
    const index = Number(remove.dataset.runDelete);
    const run = state.project.runs[index];
    const ok = await ask({
      title: `حذف اجرای ${fa(index + 1)}؟`,
      body: `اجرای ${run.distance_m} m از دفتر این پروژه حذف می‌شود. این کار برگشت‌پذیر نیست؛ در صورت نیاز ابتدا فایل پروژه بگیرید.`,
      confirm: 'حذف اجرا',
      danger: true,
    });
    if (!ok) return;
    state.project.runs.splice(index, 1);
    if (state.editingRun === index) {
      state.editingRun = null;
      state.runDraft = { ...RUN_DEFAULT };
    } else if (state.editingRun != null && index < state.editingRun) {
      state.editingRun -= 1;
    }
    touch();
    renderRuns();
    toast('اجرا حذف شد.', 'warn');
  }
}

function download(name, data) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
  const link = h('a', { href: url, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500)?.unref?.();
}

const fileBase = () => `ates-bcos-${String(state.project.series_id || 'project').replace(/[^\w.-]+/g, '-')}`;
function exportProject() {
  download(`${fileBase()}.project.json`, enginePayload(state.project, true));
  toast('فایل پروژه ذخیره شد؛ با خط فرمان موتور هم قابل اجراست.');
}
function exportAnalysis() {
  if (!isFresh()) {
    toast('ابتدا تحلیل را به‌روز کنید.', 'warn');
    return;
  }
  download(`${fileBase()}.analysis.json`, state.analysis.data);
}

async function importFile() {
  const file = $('file').files[0];
  $('file').value = '';
  if (!file) return;
  try {
    const project = JSON.parse((await file.text()).replace(/^\uFEFF/, ''));
    if (!project || typeof project !== 'object' || Array.isArray(project)) throw new Error('فایل باید یک شیء JSON پروژه باشد.');
    for (const key of ['runs', 'layouts', 'layout_options_m']) {
      if (project[key] != null && !Array.isArray(project[key])) throw new Error(`«${key}» باید فهرست باشد.`);
    }
    if ((project.runs ?? []).some(run => !run || typeof run !== 'object' || Array.isArray(run))) throw new Error('هر اجرا باید یک شیء باشد.');
    project.runs ??= [];
    const name = project.workbench_name || (file.name ?? 'پروژه واردشده').replace(/\.json$/i, '');
    addProject(project, name);
    toast(`پروژه «${name}» باز شد. برای دیدن نتیجه، تحلیل را اجرا کنید.`);
  } catch (error) {
    banner([h('strong', null, 'فایل باز نشد: '), error.message]);
  }
}

function closeMenu() {
  $('project-actions').hidden = true;
  $('project-menu').setAttribute('aria-expanded', 'false');
}

async function menuAction(id) {
  closeMenu();
  const p = state.project;
  if (id === 'new-project') {
    const count = Object.keys(state.library.projects).length + 1;
    const name = await ask({ title: 'پروژه خالی جدید', input: { label: 'نام پروژه', value: `پروژه ${fa(count)}` }, confirm: 'ایجاد' });
    if (name) addProject(template(), name);
  } else if (id === 'new-series') {
    const suggestion = p.series_id ? `${p.series_id}-b` : 'site-02';
    const series = await ask({
      title: 'سری جدید از همین پروژه',
      body: 'همه ورودی‌ها کپی می‌شوند، دفتر اجرا و مبنای مهر خالی می‌شود. برای وقتی که جهت، بار، برنامه بهره‌برداری یا معیار عوض شده است.',
      input: { label: 'شناسه سری جدید', value: suggestion, ltr: true }, confirm: 'ایجاد سری',
    });
    if (!series) return;
    const copy = clone(p);
    copy.runs = [];
    copy.series_id = series;
    for (const key of ['baseline_physics_fingerprint', 'baseline_criteria_fingerprint', 'baseline_context_fingerprint']) delete copy[key];
    addProject(copy, `${p.workbench_name ?? 'پروژه'} · ${series}`);
  } else if (id === 'rename-project') {
    const name = await ask({ title: 'تغییر نام پروژه', input: { label: 'نام پروژه', value: p.workbench_name ?? '' }, confirm: 'ذخیره' });
    if (name) {
      p.workbench_name = name;
      saveLibrary();
      renderProjectSelect();
    }
  } else if (id === 'import') {
    $('file').click();
  } else if (id === 'export-project') {
    exportProject();
  } else if (id === 'export-analysis') {
    exportAnalysis();
  } else if (id === 'delete-project') {
    const ok = await ask({
      title: `حذف «${p.workbench_name ?? 'پروژه'}»؟`,
      body: 'پروژه و دفتر اجراهای آن از حافظه این دستگاه حذف می‌شود. اگر فایل پروژه نگرفته‌اید، ابتدا آن را ذخیره کنید.',
      confirm: 'حذف پروژه', danger: true,
    });
    if (!ok) return;
    delete state.library.projects[state.library.active];
    const next = Object.entries(state.library.projects).sort((x, y) => y[1].updated - x[1].updated)[0];
    if (next) openProject(next[0]);
    else addProject(template(), 'پروژه ۱');
  }
}

function refresh() {
  banner(null);
  go(state.page);
}

function wire() {
  for (const button of document.querySelectorAll('.rail [data-page]')) button.addEventListener('click', () => go(button.dataset.page));
  $('analyze').addEventListener('click', analyze);
  document.addEventListener('keydown', event => {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
      event.preventDefault();
      analyze();
    } else if (event.key === 'Escape' && !$('project-actions').hidden) {
      closeMenu();
      $('project-menu').focus();
    }
  });
  for (const id of ['site-form', 'goal-form', 'criteria-form']) {
    $(id).addEventListener('input', onFormInput);
    $(id).addEventListener('change', onFormInput);
    $(id).addEventListener('click', onFormClick);
  }
  $('run-form').addEventListener('input', onRunInput);
  $('run-form').addEventListener('change', onRunInput);
  $('run-form').addEventListener('submit', event => {
    event.preventDefault();
    saveRun(false);
  });
  $('save-run-analyze').addEventListener('click', () => saveRun(true));
  $('cancel-edit').addEventListener('click', () => {
    state.editingRun = null;
    state.runDraft = { ...RUN_DEFAULT };
    state.runErrors.clear();
    renderRuns();
  });
  $('history').addEventListener('click', onHistoryClick);
  $('stamp-runs').addEventListener('click', stamp);
  $('project-select').addEventListener('change', event => {
    saveLibrary();
    openProject(event.target.value);
  });
  $('project-menu').addEventListener('click', event => {
    event.stopPropagation();
    const menu = $('project-actions');
    menu.hidden = !menu.hidden;
    $('project-menu').setAttribute('aria-expanded', String(!menu.hidden));
    if (!menu.hidden) menu.querySelector('button')?.focus();
  });
  document.addEventListener('click', event => {
    if (!$('project-actions').hidden && !event.target.closest('#project-actions')) closeMenu();
  });
  for (const button of $('project-actions').querySelectorAll('button')) button.addEventListener('click', () => menuAction(button.id));
  $('file').addEventListener('change', importFile);
}

async function init() {
  wire();
  try {
    state.engine = await api('/api/engine');
  } catch (error) {
    banner([h('strong', null, 'موتور در دسترس نیست. '), error.message]);
  }
  loadLibrary();
  const active = state.library.active && state.library.projects[state.library.active] ? state.library.active : Object.keys(state.library.projects)[0];
  if (active) openProject(active);
  else addProject(template(), 'پروژه ۱');
}

export const ready = init();
export const testHooks = { state, go, saveRun, menuAction, stamp, rethreshold, isFresh };
