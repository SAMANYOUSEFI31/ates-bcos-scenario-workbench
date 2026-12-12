import { actions, alerts, comparison, goals, joinCriteria, newSeries, outcome, parseProject, quality, splitCriteria } from './scenario.mjs';

const $ = id => document.getElementById(id);
const fields = {};
const labels = {};
const groups = {
  'base-fields': [
    ['goal', 'هدف پروژه', goals],
    ['volume_mode', 'روش ورود حجم تزریق', { volume: 'حجم فصلی', flow: 'دبی و روزهای تزریق' }],
    ['volume_m3', 'حجم تزریق فصلی', 'm³', .001, 1e9],
    ['flow_m3_s', 'دبی تزریق', 'm³/s', 1e-10, 100],
    ['injection_days', 'روزهای تزریق', 'روز', .001, 365],
    ['thickness_m', 'ضخامت آبخوان', 'm', .05, 1e4],
  ],
  'layout-fields': [
    ['preferred_m', 'فاصله مدنظر (اختیاری)', 'm', .001, 1e7],
    ['layout_options_m', 'چیدمان‌های قابل بررسی (m؛ با ویرگول جدا کنید)', 'text'],
    ['land_max_m', 'سقف فاصله زمین', 'm', .001, 1e7],
    ['decision_max_m', 'سقف فاصله هدف پروژه', 'm', .001, 1e7],
    ['profile', 'سیاست مرجع هندسی', { balanced: 'متعادل', conservative: 'محافظه‌کارانه', space_constrained: 'زمین محدود' }],
    ['meaningful_step_m', 'کمترین اختلاف معنادار (پیش‌فرض ۱)', 'm', .001, 1e7],
  ],
  'site-fields': [
    ['screen_m', 'طول اسکرین', 'm', .05, 1e4],
    ['caq_j_m3_k', 'ظرفیت گرمایی حجمی آبخوان', 'J/(m³·K)', 1e5, 1e7],
    ['injection_c', 'دمای تزریق', '°C', 0, 120],
    ['ambient_c', 'دمای محیط', '°C', 0, 120],
    ['exposure_days', 'مدت مواجهه', 'روز', .01, 365],
    ['darcy_m_year', 'سرعت دارسی', 'm/year', 0, 1e5],
    ['balance_ratio', 'نسبت تعادل', '—', .01, 100],
    ['medium', 'نوع محیط', { unknown: 'نامعلوم', porous: 'متخلخل', fractured: 'شکاف‌دار' }],
  ],
  'series-fields': [
    ['series_id', 'شناسه سری', 'text'],
    ['thermal_criterion', 'معیار حرارتی', 'text'],
    ['hydraulic_criterion', 'معیار هیدرولیکی', 'text'],
    ['horizon', 'افق بررسی (با واحد)', 'text'],
    ['combined', 'معیارها و افق ترکیبی از فایل موتور', 'textarea'],
    ['assume_local_thermal_order', 'فرض روند حرارتی محلی', 'checkbox'],
  ],
  'run-fields': [
    ['distance_m', 'فاصله آزموده‌شده', 'm', .001, 1e7],
    ['quality', 'کیفیت اجرا', quality],
    ['thermal', 'نتیجه حرارتی', outcome],
    ['hydraulic', 'نتیجه هیدرولیکی', outcome],
  ],
};

function el(tag, text, attrs = {}) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}

for (const [group, definitions] of Object.entries(groups)) {
  for (const [id, label, spec, min, max] of definitions) {
    const wrap = el('div', null, { class: `field${['layout_options_m', 'combined', 'goal', 'assume_local_thermal_order'].includes(id) ? ' wide' : ''}` });
    const title = el('label', label, { for: id });
    const control = el(typeof spec === 'object' ? 'select' : spec === 'textarea' ? 'textarea' : 'input', null, { id, name: id, 'aria-describedby': `${id}-error` });
    if (typeof spec === 'object') {
      for (const [value, caption] of Object.entries(spec)) control.append(el('option', caption, { value }));
    } else if (min !== undefined) {
      Object.assign(control, { type: 'number', step: 'any', min, max, dir: 'ltr' });
      title.append(' ', el('bdi', `(${spec})`));
    } else if (spec !== 'textarea') control.type = spec;
    if (id === 'layout_options_m') control.dir = 'ltr';
    if (id === 'assume_local_thermal_order') control.setAttribute('aria-describedby', 'order-help assume_local_thermal_order-error');
    const message = el('small', null, { id: `${id}-error`, class: 'field-error', hidden: '' });
    wrap.append(title, control, message);
    if (control.type === 'checkbox') { wrap.classList.add('check'); title.prepend(control); }
    $(group).append(wrap);
    fields[id] = { control, wrap, message };
    labels[id] = label;
  }
}

let model, result, revision = 0, request = 0, analyzing = false, selected = null, editing = null;
let archives = [];
const empty = () => ({ goal: 'first_acceptable', profile: 'balanced', layout_options_m: [], runs: [], assume_local_thermal_order: false });
const criteriaIds = ['thermal_criterion', 'hydraulic_criterion', 'horizon', 'combined'];
const field = id => fields[id].control;
const set = (id, value) => field(id).type === 'checkbox' ? (field(id).checked = value === true) : (field(id).value = value ?? '');
const fmt = x => new Intl.NumberFormat('en', { maximumFractionDigits: 6, useGrouping: false }).format(x);
const distances = values => values.map(fmt).join('، ');

function notice(message = '', error = false) {
  $('notice').hidden = !message;
  $('notice').textContent = message;
  $('notice').classList.toggle('error', error);
}

function fieldError(id, text = '') {
  const { control, message } = fields[id];
  message.textContent = text;
  message.hidden = !text;
  if (text) {
    control.setAttribute('aria-invalid', 'true');
    const details = control.closest('details');
    if (details) details.open = true;
  } else control.removeAttribute('aria-invalid');
}

function constraints() {
  const flow = field('volume_mode').value === 'flow';
  fields.volume_m3.wrap.hidden = flow;
  fields.flow_m3_s.wrap.hidden = fields.injection_days.wrap.hidden = !flow;
  fields.decision_max_m.wrap.hidden = field('goal').value !== 'meet_spacing_goal';
  const hasRuns = !!model.runs.length;
  for (const id of ['series_id', ...criteriaIds, ...groups['site-fields'].map(([key]) => key),
    'volume_mode', 'volume_m3', 'flow_m3_s', 'injection_days', 'thickness_m']) field(id).disabled = hasRuns;
  const combined = !!field('combined').value;
  fields.combined.wrap.hidden = !combined;
  for (const id of criteriaIds.slice(0, 3)) fields[id].wrap.hidden = combined;
  $('synthetic').hidden = model.workbench_synthetic !== true;
}

function hydrate(project) {
  model = { ...empty(), ...project, runs: project.runs ?? [] };
  for (const id of Object.keys(fields)) {
    if (id === 'layout_options_m') set(id, model[id].join(', '));
    else if (!criteriaIds.includes(id)) set(id, model[id] ?? (field(id).tagName === 'SELECT' ? field(id).options[0].value : ''));
    fieldError(id);
  }
  for (const [id, value] of Object.entries(splitCriteria(model.criteria))) set(id, value);
  set('volume_mode', model.volume_m3 == null && (model.flow_m3_s != null || model.injection_days != null) ? 'flow' : 'volume');
  selected = null;
  resetRun();
  markChanged();
  renderArchives();
  renderHistory();
}

function readProject(validate = true, complete = true) {
  const project = { ...model };
  let firstError;
  const invalid = (id, message) => {
    if (validate) { fieldError(id, message); firstError ??= id; }
  };
  for (const group of ['base-fields', 'layout-fields', 'site-fields', 'series-fields']) {
    for (const [id] of groups[group]) {
      if (id === 'volume_mode' || criteriaIds.includes(id)) continue;
      const { control, wrap } = fields[id];
      if (validate) fieldError(id);
      delete project[id];
      if (wrap.hidden) continue;
      if (id === 'layout_options_m') {
        const entries = control.value.trim() ? control.value.split(/[,،;\n]/).map(v => v.trim()) : [];
        const list = entries.map(Number);
        if (list.some((x, i) => !entries[i] || !Number.isFinite(x) || x < .001 || x > 1e7)) invalid(id, 'فاصله‌ها باید عددی بین ۰٫۰۰۱ و ۱۰٬۰۰۰٬۰۰۰ متر باشند.');
        else project[id] = list;
      } else if (control.type === 'number') {
        const required = ['volume_m3', 'flow_m3_s', 'injection_days', 'thickness_m', 'decision_max_m'].includes(id);
        if (control.validity.badInput || (control.value && (!Number.isFinite(control.valueAsNumber) || control.valueAsNumber < Number(control.min) || control.valueAsNumber > Number(control.max)))) {
          invalid(id, `یک عدد در بازه ${control.min} تا ${control.max} وارد کنید.`);
        } else if (control.value) project[id] = control.valueAsNumber;
        else if (required && complete) invalid(id, 'وارد کردن این مقدار لازم است.');
      } else if (control.type === 'checkbox') project[id] = control.checked;
      else if (control.value.trim()) project[id] = control.value;
    }
  }
  if (project.screen_m > project.thickness_m) invalid('screen_m', 'طول اسکرین نباید از ضخامت آبخوان بیشتر باشد.');
  if (validate && field('volume_mode').value === 'flow' && project.flow_m3_s != null && project.injection_days != null) {
    const volume = project.flow_m3_s * project.injection_days * 86400;
    if (volume < .001 || volume > 1e9) invalid('flow_m3_s', 'حجم حاصل از دبی و روزهای تزریق خارج از دامنه موتور است.');
  }
  const criteria = Object.fromEntries(criteriaIds.map(id => [id, id === 'combined' ? field(id).value : field(id).value.trim()]));
  delete project.criteria;
  if (joinCriteria(criteria)) project.criteria = joinCriteria(criteria);
  if (project.runs.length) {
    if (!project.series_id) invalid('series_id', 'اجراها باید شناسه سری داشته باشند.');
    if (!project.criteria?.trim()) invalid(criteria.combined ? 'combined' : 'thermal_criterion', 'معیارهای سری و افق را وارد کنید.');
  }
  if (firstError) { field(firstError).focus(); throw new Error('ورودی‌های مشخص‌شده را بررسی کنید.'); }
  return project;
}

function resetRun() {
  editing = null;
  set('distance_m', '');
  for (const id of ['quality', 'thermal', 'hydraulic']) set(id, 'unknown');
  syncRun();
  $('run-title').textContent = 'ثبت یک اجرا';
  $('save-run').textContent = 'ثبت اجرا';
  $('cancel-run').hidden = true;
  for (const [id] of groups['run-fields']) fieldError(id);
}

function syncRun() {
  for (const id of ['thermal', 'hydraulic']) {
    field(id).disabled = field('quality').value !== 'checked';
    if (field(id).disabled) set(id, 'unknown');
  }
}

function renderHistory() {
  $('run-count').textContent = model.runs.length;
  $('history').replaceChildren();
  if (!model.runs.length) $('history').append(el('p', 'هنوز اجرایی ثبت نشده است.', { class: 'muted' }));
  model.runs.forEach((run, i) => {
    const item = el('div', null, { class: 'history-item' });
    item.append(el('p', `${fmt(run.distance_m)} m · ${quality[run.quality ?? 'unknown']} · حرارتی: ${outcome[run.thermal ?? 'unknown']} · هیدرولیکی: ${outcome[run.hydraulic ?? 'unknown']}`));
    const controls = el('div', null, { class: 'controls' });
    const edit = el('button', 'ویرایش', { 'aria-label': `ویرایش اجرای ${i + 1}` });
    edit.onclick = () => {
      resetRun();
      editing = i;
      for (const [id] of groups['run-fields']) set(id, run[id] ?? 'unknown');
      syncRun();
      $('run-title').textContent = 'ویرایش اجرا';
      $('save-run').textContent = 'ذخیره تغییر';
      $('cancel-run').hidden = false;
      field('distance_m').focus();
    };
    const remove = el('button', 'حذف', { 'aria-label': `حذف اجرای ${i + 1}` });
    remove.onclick = () => {
      if (!confirm(`اجرای ${fmt(run.distance_m)} متر حذف شود؟`)) return;
      model.runs.splice(i, 1);
      resetRun(); markChanged(); renderHistory();
    };
    controls.append(edit, remove); item.append(controls); $('history').append(item);
  });
}

function markChanged() {
  revision++;
  constraints();
  render();
}

function render() {
  const project = readProject(false);
  const fresh = result?.revision === revision ? result.data : null;
  $('goal-summary').textContent = `هدف پروژه: ${goals[project.goal] ?? 'نامشخص'}`;
  const state = analyzing ? 'در حال تحلیل' : result && !fresh ? 'نیازمند محاسبه مجدد' :
    fresh ? (fresh.geometry.missing.length ? 'داده تکمیلی ناقص' : 'تحلیل به‌روز') :
    project.thickness_m != null && (project.volume_m3 != null || (project.flow_m3_s != null && project.injection_days != null)) ? 'آماده تحلیل' : 'داده پایه ناقص';
  $('status').textContent = state;
  $('status').classList.toggle('warn', !fresh || !!fresh.geometry.missing.length);
  const body = $('decision');
  body.replaceChildren();
  if (!fresh) {
    body.append(el('p', result ? 'خروجی قبلی مبنای تصمیم فعلی نیست. برای دیدن اقدام بعدی دوباره تحلیل را اجرا کنید.' : 'داده‌های پایه را وارد کنید یا نمونه ۴.۵ را بارگذاری و تحلیل کنید.'));
  } else {
    const [title, reason] = actions[fresh.action] ?? ['اقدام ترجمه‌نشده موتور', 'توضیح اصلی را در جزئیات فنی ببینید.'];
    body.append(el('h3', title, { class: 'action-title' }));
    if (fresh.next_distance_m != null) body.append(el('bdi', `${fmt(fresh.next_distance_m)} m`, { class: 'distance', dir: 'ltr' }));
    const explanation = fresh.action === 'review_existing_runs' && fresh.tested_thermal_transition_m
      ? 'پیش از پایان بررسی محلی، نتیجه اجرای حل‌نشده داخل بازه را تکمیل کنید. این اجرا نه رد حرارتی است و نه پاس کامل.'
      : reason;
    body.append(el('p', explanation));
    const missing = fresh.geometry.missing.map(key => labels[key] ?? key);
    body.append(el('p', `نامعلوم: پاسخ مدل برای آزمون‌های انجام‌نشده و امکان‌پذیری هیدرولیکی مستقل؛ موتور آن را محاسبه نمی‌کند.${missing.length ? ` داده‌های ثبت‌نشده سایت: ${missing.join('، ')}.` : ''}`));
    for (const code of fresh.geometry.alerts) body.append(el('p', alerts[code] ?? 'هشدار موتور؛ جزئیات فنی را ببینید.', { class: 'synthetic' }));
    for (const [key, caption] of [
      ['outside_decision_goal_m', 'بیرون از سقف هدف (نه شکست مدل)'],
      ['excluded_by_land_m', 'خارج از سقف زمین'],
      ['deferred_m', 'موکول‌شده طبق دلیل بالا (نه ردشده)'],
      ['review_m', 'نیازمند بازبینی'],
      ['reported_pass_outside_goal_m', 'پاس گزارش‌شده بیرون از هدف'],
    ]) if (fresh[key].length) {
      const p = el('p', `${caption}: `);
      p.append(el('bdi', `${distances(fresh[key])} m`)); body.append(p);
    }
    body.append(el('p', `قاعده هندسی · حد ${fmt(fresh.policy_floor_m)} m · هدف ${fmt(fresh.policy_target_m)} m؛ نه نتیجه آزمون و نه حد هیدرولیکی.`, { class: 'geometry-note' }));
  }
  $('raw-state').textContent = result ? (fresh ? 'خروجی خام ورودی فعلی' : 'خروجی خام قبلی — نیازمند محاسبه مجدد') : 'هنوز خروجی موتور وجود ندارد.';
  $('action-code').textContent = result?.data.action ?? '';
  $('raw').textContent = result ? JSON.stringify(result.data, null, 2) : '';
  $('export-analysis').disabled = !fresh;
  renderComparison(project, fresh);
}

function renderComparison(project, fresh) {
  const rows = comparison(project, fresh);
  const chart = $('chart'), table = $('comparison'), legend = $('legend');
  chart.replaceChildren(); table.replaceChildren(); legend.replaceChildren();
  const refs = [];
  function pick(row) {
    selected = row.distance;
    for (const [value, button] of refs) button.setAttribute('aria-pressed', String(value === selected));
    const details = $('selection');
    details.replaceChildren(el('strong', `${fmt(row.distance)} m · ${role(row)}`));
    if (row.runs.length) {
      const list = el('ul');
      for (const r of row.runs) list.append(el('li', `${quality[r.quality ?? 'unknown']}؛ حرارتی: ${outcome[r.thermal ?? 'unknown']}؛ هیدرولیکی: ${outcome[r.hydraulic ?? 'unknown']}`));
      details.append(list);
    } else details.append(el('p', 'هیچ اجرای ثبت‌شده‌ای در این فاصله وجود ندارد.'));
  }
  const role = row => [row.reference && 'مرجع هندسی، نه محل تأییدشده', row.next && 'پیشنهاد بعدی', row.listed && 'فهرست‌شده',
    row.preferred && 'مدنظر مهندس', ...row.roles].filter(Boolean).join(' · ') || 'خارج از فهرست چیدمان';
  const scope = row => [
    project.land_max_m == null ? 'بدون سقف زمین' : row.outsideLand ? 'خارج از سقف زمین' : 'در سقف زمین',
    project.decision_max_m == null ? 'بدون سقف هدف' : row.outsideGoal ? 'بیرون از هدف' : 'در سقف هدف',
  ].join('، ');
  const flags = [['○', 'فهرست‌شده'], ['■', 'آزموده‌شده'], ['◆', 'پیشنهاد بعدی'], ['△', 'مرجع هندسی'], ['◇', 'مدنظر مهندس'], ['!', 'بیرون از هدف'], ['×', 'خارج از سقف زمین']];
  for (const [icon, label] of flags) legend.append(el('span', `${icon} ${label}`));
  const limits = [[project.land_max_m, 'سقف زمین', 'land'], [project.decision_max_m, 'سقف هدف', 'goal']].filter(([v]) => v != null);
  const bracket = fresh?.tested_thermal_transition_m;
  const values = [...rows.map(r => r.distance), ...limits.map(([v]) => v), ...(bracket ?? [])];
  if (!values.length) chart.append(el('p', 'هنوز فاصله‌ای برای نمایش وجود ندارد.', { dir: 'rtl' }));
  else {
    const min = values.reduce((lo, v) => Math.min(lo, v), Infinity), max = values.reduce((hi, v) => Math.max(hi, v), -Infinity);
    const spread = max - min || Math.max(1, max * .1);
    const start = Math.max(0, min - spread * .12), end = max + spread * .12;
    const pos = v => `${(v - start) / (end - start) * 100}%`;
    const axis = el('div', null, { class: 'axis', role: 'group', 'aria-label': 'محور فاصله از چپ به راست، متر' });
    chart.append(axis);
    for (let i = 0; i <= 5; i++) {
      const value = start + i * (end - start) / 5;
      const tick = el('span', `${fmt(value)} m`, { class: 'tick' });
      tick.style.left = pos(value); axis.append(tick);
    }
    for (const [value, label, type] of limits) {
      const line = el('div', null, { class: `limit ${type}` });
      line.style.left = pos(value); axis.append(line);
      const caption = el('span', `${label}: ${fmt(value)} m`, { dir: 'rtl', class: `limit-caption ${type}` });
      caption.style.left = pos(value); axis.append(caption);
    }
    if (bracket) {
      const [lo, hi] = bracket;
      const link = el('div', null, { class: 'bracket', 'aria-hidden': 'true' });
      link.style.left = pos(lo); link.style.width = pos(hi - lo + start); axis.append(link);
      chart.append(el('p', `بازه بین دو نتیجه آزموده‌شده: ${fmt(lo)} تا ${fmt(hi)} متر؛ نتیجه داخل بازه نامعلوم است.`, { dir: 'rtl' }));
    }
    rows.forEach((row, i) => {
      const icon = `${row.reference ? '△' : ''}${row.next ? '◆' : ''}${row.runs.length ? '■' : ''}${row.listed && !row.runs.length ? '○' : ''}` || '◇';
      const flagsText = `${row.outsideGoal ? '!' : ''}${row.outsideLand ? '×' : ''}`;
      const evidence = row.runs.map(r => [quality[r.quality ?? 'unknown'][0], outcome[r.thermal ?? 'unknown'][0], outcome[r.hydraulic ?? 'unknown'][0]].join('/')).join(' · ');
      const name = `${fmt(row.distance)} متر؛ ${role(row)}؛ ${scope(row)}`;
      const button = el('button', `${icon}${flagsText}${evidence ? ` ${evidence}` : ''}`, {
        class: `point${row.next ? ' next' : ''}`, title: name, 'aria-label': name, 'aria-pressed': 'false',
      });
      button.style.left = pos(row.distance); button.style.top = `${55 + (i % 3) * 26}px`;
      button.onclick = () => pick(row); refs.push([row.distance, button]); axis.append(button);
    });
    chart.append(el('p', 'در نماد اجرای ثبت‌شده: کیفیت / حرارتی / هیدرولیکی · ✓ بررسی‌شده یا پاس · × نامعتبر یا رد · ؟ نامعلوم', { class: 'muted', dir: 'rtl' }));
  }
  for (const row of rows) {
    const tr = el('tr');
    const cell = el('td');
    const button = el('button', fmt(row.distance), { 'aria-pressed': 'false', dir: 'ltr', 'aria-label': `${fmt(row.distance)} متر` });
    button.onclick = () => pick(row); refs.push([row.distance, button]);
    cell.append(button); tr.append(cell, el('td', scope(row)));
    for (const [key, dictionary] of [['quality', quality], ['thermal', outcome], ['hydraulic', outcome]]) {
      const td = el('td');
      if (!row.runs.length) td.textContent = '— بدون اجرا';
      for (const [i, run] of row.runs.entries()) td.append(el('div', `${row.runs.length > 1 ? `${i + 1}. ` : ''}${dictionary[run[key] ?? 'unknown']}`));
      tr.append(td);
    }
    tr.append(el('td', role(row))); table.append(tr);
  }
  if (!rows.length) {
    const tr = el('tr'); tr.append(el('td', 'چیدمان یا اجرای ثبت‌شده‌ای وجود ندارد.', { colspan: '6' })); table.append(tr);
  }
  const current = rows.find(r => r.distance === selected);
  if (current) pick(current); else $('selection').replaceChildren();
}

async function api(path, payload) {
  let response;
  try {
    response = await fetch(path, payload === undefined ? {} : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
    });
  } catch (error) {
    console.error(error);
    throw new Error('اتصال به موتور برقرار نیست؛ برنامه را از نشانی سرور محلی باز کنید.');
  }
  if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('این پیش‌نمایش به سرور موتور دسترسی ندارد.');
  const data = await response.json();
  if (!response.ok) throw new Error(data.error ?? `خطای موتور (${response.status})`);
  return data;
}

function showEngineError(error) {
  const key = error.message.split(/[: ]/)[0];
  if (Object.hasOwn(fields, key)) { fieldError(key, error.message); field(key).focus(); }
  notice(error.message, true);
}

$('project').onsubmit = async event => {
  event.preventDefault(); notice();
  const token = ++request;
  try {
    const project = readProject();
    const snapshot = revision;
    analyzing = true; render();
    const data = await api('/api/analyze', project);
    if (token === request) result = { data, revision: snapshot };
  } catch (error) { if (token === request) showEngineError(error); }
  finally { if (token === request) { analyzing = false; render(); } }
};

for (const group of ['base-fields', 'site-fields', 'layout-fields', 'series-fields']) {
  $(group).addEventListener('input', event => { if (Object.hasOwn(fields, event.target.id)) fieldError(event.target.id); notice(); markChanged(); });
}
field('quality').onchange = syncRun;
$('cancel-run').onclick = resetRun;
$('run-form').onsubmit = event => {
  event.preventDefault(); notice();
  let missing = null;
  function check(id, ok, message) {
    fieldError(id, ok ? '' : message);
    if (!ok) missing ??= id;
  }
  const series = field('series_id').value;
  check('series_id', !!series.trim(), 'برای ثبت اجرا، شناسه سری را وارد کنید.');
  if (!field('combined').value.trim()) {
    for (const id of criteriaIds.slice(0, 3)) check(id, !!field(id).value.trim(), 'برای مقایسه، این مشخصه سری را وارد کنید.');
  }
  const value = field('distance_m').valueAsNumber;
  check('distance_m', Number.isFinite(value) && value >= .001 && value <= 1e7, 'فاصله عددی بین ۰٫۰۰۱ و ۱۰٬۰۰۰٬۰۰۰ متر وارد کنید.');
  if (missing) { field(missing).focus(); return; }
  const row = { ...(editing == null ? {} : model.runs[editing]), series_id: series, distance_m: value };
  for (const id of ['quality', 'thermal', 'hydraulic']) row[id] = field(id).value;
  if (editing == null) model.runs.push(row); else model.runs[editing] = row;
  selected = value;
  resetRun(); markChanged(); renderHistory(); notice('اجرا در سری فعال ذخیره شد.');
};

function renderArchives() {
  $('archive').parentElement.hidden = !archives.length;
  $('archive').replaceChildren(el('option', 'انتخاب سری دیگر…', { value: '' }));
  archives.forEach((p, i) => $('archive').append(el('option', p.series_id || 'سری بدون نام', { value: i })));
}

$('new-series').onclick = () => {
  try {
    const current = readProject(true, false);
    let index = archives.length + 1;
    while ([current, ...archives].some(p => p.series_id === `series-${index}`)) index++;
    archives.push(current);
    hydrate(newSeries(current, `series-${index}`));
    field('series_id').focus();
    notice('سری جدید خالی است؛ سابقه قبلی فقط در سری پیشین باقی مانده است.');
  } catch (error) { showEngineError(error); }
};
$('archive').onchange = () => {
  if (!$('archive').value) return;
  try {
    const current = readProject(true, false);
    const [next] = archives.splice(Number($('archive').value), 1);
    archives.push(current);
    hydrate(next); notice('سری فعال تغییر کرد.');
  } catch (error) { showEngineError(error); renderArchives(); }
};

$('add-preferred').onclick = () => {
  try {
    const p = readProject(true, false);
    if (p.preferred_m == null) { fieldError('preferred_m', 'ابتدا فاصله مدنظر را وارد کنید.'); field('preferred_m').focus(); return; }
    if (p.layout_options_m.includes(p.preferred_m)) { notice('این فاصله از قبل در فهرست است.'); return; }
    if (!confirm(`تأیید می‌کنید که چیدمان ${fmt(p.preferred_m)} متر قابل بررسی است؟`)) return;
    set('layout_options_m', [...p.layout_options_m, p.preferred_m].join(', ')); markChanged();
  } catch (error) { showEngineError(error); }
};

function switchProject(project) {
  request++; analyzing = false; result = null; archives = []; hydrate(project); notice();
}

function confirmReplace() {
  return !(model.runs.length || archives.length || Object.hasOwn(readProject(false), 'thickness_m')) ||
    confirm('پروژه فعلی و سری‌های این نشست جایگزین شوند؟ در صورت نیاز ابتدا خروجی بگیرید.');
}

$('empty').onclick = () => { if (confirmReplace()) switchProject(empty()); };
$('sample').onclick = async () => {
  if (!confirmReplace()) return;
  const snapshot = revision;
  try {
    const sample = await api('/api/sample');
    if (snapshot !== revision) { notice('ورودی تغییر کرده؛ برای جایگزینی، بارگیری نمونه را دوباره بزنید.'); return; }
    switchProject({ ...sample, workbench_synthetic: true });
  } catch (error) { showEngineError(error); }
};
$('import').onclick = () => $('file').click();
$('file').onchange = async () => {
  const file = $('file').files[0];
  $('file').value = '';
  if (!file || !confirmReplace()) return;
  try {
    const project = parseProject(await file.text());
    for (const id of Object.keys(fields)) {
      if (!Object.hasOwn(project, id) || project[id] == null) continue;
      const c = field(id), value = project[id];
      if ((c.type === 'number' && !Number.isFinite(value)) ||
        (c.type === 'checkbox' && typeof value !== 'boolean') ||
        (c.tagName === 'SELECT' && ![...c.options].some(o => o.value === value)) ||
        (id === 'series_id' && typeof value !== 'string')) {
        throw new Error(`${labels[id]}: نوع یا مقدار ورودی معتبر نیست.`);
      }
    }
    if (project.volume_m3 != null && (project.flow_m3_s != null || project.injection_days != null)) throw new Error('JSON باید حجم یا ترکیب دبی و روزها را داشته باشد، نه هر دو.');
    if (project.decision_max_m != null && project.goal !== 'meet_spacing_goal') throw new Error('سقف هدف فقط برای هدف رسیدن به فاصله هدف معتبر است.');
    switchProject(project); notice('ورودی موتور بارگذاری شد.');
  } catch (error) { notice(`ورود JSON انجام نشد: ${error.message}`, true); }
};

function download(name, data) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
  const link = el('a', null, { href: url, download: name });
  document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
$('export').onclick = () => {
  try { download('ates-project.json', readProject(true, false)); }
  catch (error) { showEngineError(error); }
};
$('export-analysis').onclick = () => {
  if (result?.revision === revision) download('ates-analysis.json', result.data);
};

hydrate(empty());
