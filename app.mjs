import {
  actions, comparison, evidence, goals, humanAlert, humanMissing, joinCriteria,
  margin, newSeries, outcome, parseProject, quality, spacing, splitCriteria,
} from './scenario.mjs';

const $ = id => document.getElementById(id);
const fields = {};
const labels = {};
const fieldHelp = {
  layout_options_m: 'فقط فاصله‌هایی را وارد کنید که مهندس قابل بررسی دانسته است؛ این فهرست با فاصله مدنظر یکی نیست.',
  layouts_json: 'برای چیدمان‌های هم‌فاصله با هندسه متفاوت، آرایه JSON با شناسه یکتا وارد کنید. با فهرست ساده هم‌زمان استفاده نشود.',
  preferred_m: 'صرفاً ترجیح مهندس است و تا تأیید صریح به فهرست چیدمان‌ها اضافه نمی‌شود.',
  land_max_m: 'محدودیت فیزیکی زمین؛ مستقل از سقف هدف پروژه.',
  decision_max_m: 'سقف هدف این سری؛ مستقل از مساحت قابل استفاده زمین.',
  load_factor: 'فقط در مسیر دبی استفاده می‌شود؛ موتور در صورت خالی‌بودن، مقدار پیش‌فرض خودش را به کار می‌برد.',
  assume_local_thermal_order: 'فرض محلی برای هدایت جست‌وجو است؛ تأیید فاصله یا مجوز برون‌یابی نیست.',
  strict_comparability: 'اجرای بدون مهر مقایسه‌پذیری را از شواهد فعال کنار می‌گذارد.',
  conductivity_w_m_k: 'در صورت خالی‌بودن، مقدار پیش‌فرض موتور استفاده می‌شود.',
  caq_j_m3_k: 'در صورت خالی‌بودن، مقدار پیش‌فرض موتور استفاده می‌شود.',
  thermal_margin: 'فقط اگر نتیجه حرارتی معلوم باشد ثبت می‌شود؛ موتور آن را شاهد حاشیه می‌داند، نه داده دمایی.',
};

const groups = {
  'base-fields': [
    ['goal', 'هدف پروژه', goals],
    ['volume_mode', 'روش ورود حجم تزریق', { volume: 'حجم فصلی', flow: 'دبی و روزهای تزریق' }],
    ['volume_m3', 'حجم تزریق فصلی', 'number', 'm³', 0.001, 1e9],
    ['flow_m3_s', 'دبی تزریق', 'number', 'm³/s', 1e-10, 100],
    ['injection_days', 'روزهای تزریق', 'number', 'روز', 0.001, 365],
    ['load_factor', 'ضریب بار در مسیر دبی (اختیاری)', 'number', '—', 0.05, 1],
    ['thickness_m', 'ضخامت آبخوان', 'number', 'm', 0.05, 1e4],
  ],
  'layout-fields': [
    ['preferred_m', 'فاصله مدنظر مهندس (اختیاری)', 'number', 'm', 0.001, 1e7],
    ['preferred_layout_id', 'شناسه چیدمان مدنظر (اختیاری)', 'text'],
    ['layout_options_m', 'فاصله‌های قابل بررسی (فهرست ساده)', 'text'],
    ['layouts_json', 'چیدمان‌های شناسه‌دار (JSON، اختیاری)', 'textarea'],
    ['land_max_m', 'سقف فاصله زمین', 'number', 'm', 0.001, 1e7],
    ['decision_max_m', 'سقف فاصله هدف پروژه', 'number', 'm', 0.001, 1e7],
    ['profile', 'پروفایل سیاست هندسی', { balanced: 'متعادل', conservative: 'محافظه‌کارانه', space_constrained: 'زمین محدود' }],
    ['start_bias', 'جهت مرجع شروع', { neutral: 'متعادل', wider: 'بازتر', shorter: 'کوتاه‌تر' }],
    ['meaningful_step_m', 'گام معنادار جست‌وجو', 'number', 'm', 0.001, 1e7],
    ['allow_below_policy_floor', 'اجازه آزمون تشخیصی زیر کف سیاست', 'checkbox'],
    ['strict_comparability', 'الزام مهر مقایسه‌پذیری اجراها', 'checkbox'],
    ['assume_local_thermal_order', 'فرض روند حرارتی محلی', 'checkbox'],
  ],
  'site-fields': [
    ['screen_m', 'طول اسکرین', 'number', 'm', 0.05, 1e4],
    ['caq_j_m3_k', 'ظرفیت گرمایی حجمی آبخوان', 'number', 'J/(m³·K)', 1e5, 1e7],
    ['conductivity_w_m_k', 'رسانندگی گرمایی', 'number', 'W/(m·K)', 0.01, 20],
    ['injection_c', 'دمای تزریق', 'number', '°C', 0, 120],
    ['ambient_c', 'دمای محیط', 'number', '°C', 0, 120],
    ['exposure_days', 'مدت مواجهه', 'number', 'روز', 0.01, 365],
    ['darcy_m_year', 'سرعت دارسی', 'number', 'm/year', 0, 1e5],
    ['balance_ratio', 'نسبت تعادل فصلی', 'number', '—', 0.01, 100],
    ['medium', 'نوع محیط', { unknown: 'نامعلوم', porous: 'متخلخل', fractured: 'شکاف‌دار' }],
  ],
  'series-fields': [
    ['series_id', 'شناسه سری', 'text'],
    ['thermal_criterion', 'معیار حرارتی', 'text'],
    ['hydraulic_criterion', 'معیار هیدرولیکی', 'text'],
    ['horizon_years', 'افق بررسی', 'number', 'سال', 0.1, 200],
    ['model_version', 'نسخه مدل بیرونی (اختیاری)', 'text'],
    ['criteria_raw', 'متن معیار اصلی فایل موتور', 'textarea'],
  ],
  'run-fields': [
    ['distance_m', 'فاصله آزموده‌شده', 'number', 'm', 0.001, 1e7],
    ['layout_id', 'شناسه چیدمان اجرا (اختیاری)', 'text'],
    ['quality', 'کیفیت اجرا', quality],
    ['thermal', 'نتیجه حرارتی', outcome],
    ['hydraulic', 'نتیجه هیدرولیکی', outcome],
    ['thermal_margin', 'حاشیه حرارتی', margin],
  ],
};

function el(tag, text, attrs = {}) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}

for (const [group, definitions] of Object.entries(groups)) {
  for (const [id, label, spec, unit, min, max] of definitions) {
    const wide = ['goal', 'layout_options_m', 'layouts_json', 'assume_local_thermal_order',
      'allow_below_policy_floor', 'strict_comparability', 'criteria_raw'].includes(id);
    const wrap = el('div', null, { class: `field${wide ? ' wide' : ''}` });
    const title = el('label', label, { for: id });
    const control = el(typeof spec === 'object' ? 'select' : spec === 'textarea' ? 'textarea' : 'input', null, {
      id, name: id, 'aria-describedby': `${id}-help ${id}-error`,
    });
    if (typeof spec === 'object') {
      for (const [value, caption] of Object.entries(spec)) control.append(el('option', caption, { value }));
    } else if (spec === 'number') {
      Object.assign(control, { type: 'number', step: 'any', min, max, dir: 'ltr' });
      if (unit) title.append(' ', el('bdi', `(${unit})`));
    } else if (spec === 'checkbox') {
      control.type = 'checkbox';
    } else if (spec !== 'textarea') {
      control.type = 'text';
      if (['layout_options_m', 'preferred_layout_id', 'layout_id', 'series_id'].includes(id)) control.dir = 'ltr';
    }
    if (id === 'layout_options_m') {
      control.dir = 'ltr';
      control.placeholder = '130, 140, 150';
    }
    if (id === 'layouts_json') {
      control.dir = 'ltr';
      control.placeholder = '[{"layout_id":"NS-140","distance_m":140}]';
      control.rows = 3;
    }
    if (id === 'criteria_raw') control.rows = 3;
    const help = fieldHelp[id] ? el('small', fieldHelp[id], { id: `${id}-help`, class: 'field-help' }) : null;
    const error = el('small', null, { id: `${id}-error`, class: 'field-error', hidden: '' });
    wrap.append(title, control);
    if (help) wrap.append(help);
    wrap.append(error);
    if (spec === 'checkbox') {
      wrap.classList.add('check');
      title.prepend(control);
    }
    $(group).append(wrap);
    fields[id] = { control, wrap, message: error };
    labels[id] = label;
  }
}

let model, result, revision = 0, request = 0, analyzing = false, selected = null, editing = null;
let archives = [];
const empty = () => ({
  goal: 'first_acceptable',
  profile: 'balanced',
  start_bias: 'neutral',
  medium: 'unknown',
  layout_options_m: [],
  runs: [],
  assume_local_thermal_order: false,
  strict_comparability: false,
  allow_below_policy_floor: false,
});
const physicalIds = [
  'volume_mode', 'volume_m3', 'flow_m3_s', 'injection_days', 'load_factor', 'thickness_m',
  'screen_m', 'caq_j_m3_k', 'conductivity_w_m_k', 'injection_c', 'ambient_c',
  'exposure_days', 'darcy_m_year', 'balance_ratio', 'medium',
];
const criteriaIds = ['thermal_criterion', 'hydraulic_criterion', 'horizon_years', 'model_version', 'criteria_raw'];
const field = id => fields[id].control;
const set = (id, value) => field(id).type === 'checkbox'
  ? (field(id).checked = value === true)
  : (field(id).value = value ?? '');
const fmt = value => new Intl.NumberFormat('en', { maximumFractionDigits: 6, useGrouping: false }).format(value);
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
  for (const id of ['flow_m3_s', 'injection_days', 'load_factor']) fields[id].wrap.hidden = !flow;
  fields.decision_max_m.wrap.hidden = field('goal').value !== 'meet_spacing_goal';
  const rawCriteria = !!field('criteria_raw').value.trim();
  const splitCriteriaPresent = !!field('thermal_criterion').value.trim() && !!field('hydraulic_criterion').value.trim();
  fields.criteria_raw.wrap.hidden = splitCriteriaPresent && !rawCriteria;

  const hasRuns = !!model.runs.length;
  for (const id of [...physicalIds, 'series_id', ...criteriaIds]) {
    if (id !== 'volume_mode' && Object.hasOwn(fields, id)) field(id).disabled = hasRuns;
  }
  field('volume_mode').disabled = hasRuns;
  $('synthetic').hidden = model.workbench_synthetic !== true;
}

function hydrate(project) {
  model = { ...empty(), ...project, runs: project.runs ?? [] };
  for (const id of Object.keys(fields)) {
    if (id === 'layout_options_m') set(id, (model.layout_options_m ?? []).join(', '));
    else if (id === 'layouts_json') set(id, model.layouts?.length ? JSON.stringify(model.layouts, null, 2) : '');
    else if (!criteriaIds.includes(id) && !['volume_mode', ...groups['run-fields'].map(([key]) => key)].includes(id)) {
      set(id, model[id] ?? (field(id).tagName === 'SELECT' ? field(id).options[0].value : ''));
    }
    fieldError(id);
  }
  const criteria = splitCriteria(model.criteria ?? '');
  for (const [id, value] of Object.entries(criteria)) set(id, value);
  for (const id of ['thermal_criterion', 'hydraulic_criterion', 'horizon_years', 'model_version']) {
    if (model[id] != null) set(id, model[id]);
  }
  for (const [id, value] of Object.entries(model)) {
    if (Object.hasOwn(fields, id) && !['layout_options_m', 'layouts_json', ...criteriaIds].includes(id)) set(id, value);
  }
  set('volume_mode', model.volume_m3 == null && (model.flow_m3_s != null || model.injection_days != null) ? 'flow' : 'volume');
  selected = null;
  resetRun();
  markChanged();
  renderArchives();
  renderHistory();
}

function readProject(validate = true, complete = true) {
  const project = { ...model, runs: [...(model.runs ?? [])] };
  const controlled = Object.keys(fields);
  for (const id of controlled) delete project[id];
  for (const id of ['criteria', 'layouts', 'layout_options_m', 'volume_m3', 'flow_m3_s', 'injection_days', 'load_factor']) {
    delete project[id];
  }
  let firstError;
  const invalid = (id, message) => {
    if (validate) {
      fieldError(id, message);
      firstError ??= id;
    }
  };
  for (const group of ['base-fields', 'layout-fields', 'site-fields', 'series-fields']) {
    for (const [id] of groups[group]) {
      if (['volume_mode', ...criteriaIds, 'layout_options_m', 'layouts_json'].includes(id)) continue;
      const { control, wrap } = fields[id];
      if (validate) fieldError(id);
      if (wrap.hidden) continue;
      if (control.type === 'number') {
        const required = id === 'thickness_m'
          || (id === 'volume_m3' && field('volume_mode').value === 'volume')
          || (['flow_m3_s', 'injection_days'].includes(id) && field('volume_mode').value === 'flow')
          || (id === 'decision_max_m' && field('goal').value === 'meet_spacing_goal');
        const value = control.valueAsNumber;
        if (control.validity.badInput || (control.value && (!Number.isFinite(value) ||
          value < Number(control.min) || value > Number(control.max)))) {
          invalid(id, `یک عدد در بازه ${control.min} تا ${control.max} وارد کنید.`);
        } else if (control.value) project[id] = value;
        else if (required && complete) invalid(id, 'وارد کردن این مقدار لازم است.');
      } else if (control.type === 'checkbox') {
        project[id] = control.checked;
      } else if (control.tagName === 'SELECT') {
        project[id] = control.value;
      } else if (control.value.trim()) {
        project[id] = control.value.trim();
      }
    }
  }

  const flow = field('volume_mode').value === 'flow';
  if (flow) delete project.volume_m3;
  else {
    delete project.flow_m3_s;
    delete project.injection_days;
    delete project.load_factor;
  }

  const simpleText = field('layout_options_m').value.trim();
  const simpleEntries = simpleText ? simpleText.split(/[,،;\n]/).map(value => value.trim()) : [];
  const simpleLayouts = simpleEntries.map(Number);
  if (simpleLayouts.some((value, index) => !simpleEntries[index] || !Number.isFinite(value) || value < 0.001 || value > 1e7)) {
    invalid('layout_options_m', 'فاصله‌ها باید عددی بین ۰٫۰۰۱ و ۱۰٬۰۰۰٬۰۰۰ متر باشند.');
  }
  const structuredText = field('layouts_json').value.trim();
  let structured = [];
  if (structuredText) {
    try {
      structured = JSON.parse(structuredText);
      if (!Array.isArray(structured) || structured.some(row => !row || typeof row.layout_id !== 'string' ||
        !row.layout_id.trim() || !Number.isFinite(row.distance_m) || row.distance_m < 0.001 || row.distance_m > 1e7)) {
        throw new Error('هر مورد باید layout_id متنی و distance_m عددی معتبر داشته باشد.');
      }
    } catch (error) {
      invalid('layouts_json', `JSON چیدمان معتبر نیست: ${error.message}`);
    }
  }
  if (structured.length && simpleText) {
    invalid('layouts_json', 'فهرست ساده و چیدمان شناسه‌دار را هم‌زمان وارد نکنید.');
    invalid('layout_options_m', 'فهرست ساده و چیدمان شناسه‌دار را هم‌زمان وارد نکنید.');
  }
  if (structured.length) project.layouts = structured;
  else project.layout_options_m = simpleLayouts;

  if (project.screen_m != null && project.thickness_m != null && project.screen_m > project.thickness_m) {
    invalid('screen_m', 'طول اسکرین نباید از ضخامت آبخوان بیشتر باشد.');
  }
  if (flow && complete && project.flow_m3_s != null && project.injection_days != null) {
    const calculated = project.flow_m3_s * project.injection_days * 86400 * (project.load_factor ?? 1);
    if (!Number.isFinite(calculated) || calculated < 0.001 || calculated > 1e9) {
      invalid('flow_m3_s', 'حجم حاصل از دبی، روزها و ضریب بار خارج از دامنه موتور است.');
    }
  }
  if (field('goal').value !== 'meet_spacing_goal') delete project.decision_max_m;

  const horizonControl = field('horizon_years');
  if (horizonControl.value) {
    const horizon = horizonControl.valueAsNumber;
    if (horizonControl.validity.badInput || !Number.isFinite(horizon) ||
      horizon < Number(horizonControl.min) || horizon > Number(horizonControl.max)) {
      invalid('horizon_years', `افق بررسی باید عددی بین ${horizonControl.min} و ${horizonControl.max} سال باشد.`);
    } else project.horizon_years = horizon;
  }
  const modelVersion = field('model_version').value.trim();
  if (modelVersion) project.model_version = modelVersion;
  const criteria = joinCriteria({
    thermal_criterion: field('thermal_criterion').value.trim(),
    hydraulic_criterion: field('hydraulic_criterion').value.trim(),
    criteria_raw: field('criteria_raw').value.trim(),
  });
  if (criteria) project.criteria = criteria;
  if (project.runs.length) {
    if (!project.series_id) invalid('series_id', 'اجراها باید شناسه سری داشته باشند.');
    if (!criteria) invalid('thermal_criterion', 'معیارهای سری را وارد کنید.');
  }
  if (firstError) {
    field(firstError).focus();
    throw new Error('ورودی‌های مشخص‌شده را بررسی کنید.');
  }
  return project;
}

function resetRun() {
  editing = null;
  for (const id of ['distance_m', 'layout_id']) set(id, '');
  for (const id of ['quality', 'thermal', 'hydraulic', 'thermal_margin']) set(id, 'unknown');
  syncRun();
  $('run-title').textContent = 'ثبت یک اجرا';
  $('save-run').textContent = 'ثبت اجرا';
  $('cancel-run').hidden = true;
  for (const [id] of groups['run-fields']) fieldError(id);
}

function syncRun() {
  const checked = field('quality').value === 'checked';
  for (const id of ['thermal', 'hydraulic']) {
    field(id).disabled = !checked;
    if (!checked) set(id, 'unknown');
  }
  field('thermal_margin').disabled = !checked || field('thermal').value === 'unknown';
  if (field('thermal_margin').disabled) set('thermal_margin', 'unknown');
}

function renderHistory() {
  $('run-count').textContent = model.runs.length;
  $('history').replaceChildren();
  if (!model.runs.length) $('history').append(el('p', 'هنوز اجرایی از مدل بیرونی ثبت نشده است.', { class: 'muted' }));
  model.runs.forEach((run, index) => {
    const item = el('article', null, { class: 'history-item' });
    const heading = el('h4', `${fmt(run.distance_m)} m${run.layout_id ? ` · ${run.layout_id}` : ''}`, { dir: 'ltr' });
    item.append(heading, el('p', `${quality[run.quality ?? 'unknown']} · حرارتی: ${outcome[run.thermal ?? 'unknown']} · هیدرولیکی: ${outcome[run.hydraulic ?? 'unknown']}`));
    if ((run.thermal_margin ?? 'unknown') !== 'unknown') {
      item.append(el('p', `حاشیه حرارتی: ${margin[run.thermal_margin]}`));
    }
    const controls = el('div', null, { class: 'controls' });
    const edit = el('button', 'ویرایش', { 'aria-label': `ویرایش اجرای ${index + 1}` });
    edit.onclick = () => {
      resetRun();
      editing = index;
      for (const [id] of groups['run-fields']) set(id, run[id] ?? 'unknown');
      syncRun();
      $('run-title').textContent = 'ویرایش اجرای ثبت‌شده';
      $('save-run').textContent = 'ذخیره تغییر';
      $('cancel-run').hidden = false;
      field('distance_m').focus();
    };
    const remove = el('button', 'حذف', { 'aria-label': `حذف اجرای ${index + 1}` });
    remove.onclick = () => {
      if (!confirm(`اجرای ${fmt(run.distance_m)} متر حذف شود؟`)) return;
      model.runs.splice(index, 1);
      resetRun();
      markChanged();
      renderHistory();
    };
    controls.append(edit, remove);
    item.append(controls);
    $('history').append(item);
  });
}

function markChanged() {
  revision++;
  constraints();
  render();
}

const siteStatus = {
  screened_ok: 'بدون هشدار هندسی ثبت‌شده',
  data_needed: 'داده تکمیلی لازم',
  caution: 'نیازمند توجه',
  high_risk: 'ریسک بالا در قاعده',
  out_of_envelope: 'خارج از دامنه قاعده',
};
const driverOrigin = {
  cold_start_physics: 'مرجع فیزیکی شروع',
  goal_satisfied: 'هدف سری محقق‌شده',
  constraint: 'محدودیت ورودی',
  envelope: 'دامنه مدل',
  site_viability: 'امکان‌پذیری سایت',
  hydraulic: 'شواهد هیدرولیکی',
  thermal: 'شواهد حرارتی',
  evidence_conflict: 'تعارض شواهد',
  layout_geometry: 'هویت هندسه',
  model_or_heterogeneity: 'ناهمگنی یا پاسخ مدل',
  data_gap: 'کمبود شواهد',
  search_exhausted: 'پایان گزینه‌های فهرست',
  layout_resolution: 'تفکیک گزینه‌های فهرست',
  policy: 'قاعده سیاست',
  urban_tight_tier: 'فاصله محدود شهری',
};
const driverFactor = {
  no_model_runs_yet: 'اجرای مدل هنوز ثبت نشده است.',
  none: 'عامل محدودکننده‌ای برای هدف فعلی گزارش نشده است.',
  open_advisories: 'هشدارهای سایت باز هستند.',
  missing_layout_options: 'فهرست چیدمان قابل بررسی لازم است.',
  hard_spacing_cap: 'سقف زمین یا هدف با فهرست موجود سازگار نیست.',
  below_policy_floor: 'سقف سخت زیر کف سیاست فاصله است.',
  cap_below_policy_floor: 'سقف سخت زیر کف سیاست فاصله است.',
  preferred_below_policy_floor: 'فاصله مدنظر زیر کف سیاست فاصله است.',
  all_options_too_close: 'همه گزینه‌ها زیر کف سیاست فاصله‌اند.',
  remaining_options_too_close: 'گزینه‌های باقی‌مانده زیر کف سیاست فاصله‌اند.',
  tolerance_reached: 'گام معنادار بین نتایج حرارتی حاصل شده است.',
  no_listed_option_in_bracket: 'داخل بازه حرارتی گزینه فهرست‌شده‌ای وجود ندارد.',
  no_untested_options_in_scope: 'گزینه آزموده‌نشده‌ای در محدوده باقی نمانده است.',
  unresolved_runs: 'نتایج ناقص یا بررسی‌نشده باقی مانده‌اند.',
  missing_hydraulic_evidence: 'نتیجه هیدرولیکی هنوز معلوم نیست.',
  conflicting_runs_same_layout: 'برای یک چیدمان نتایج متناقض ثبت شده است.',
  non_monotonic_thermal_response: 'روند حرارتی با فاصله یکنواخت نیست.',
  drawdown_or_hydraulic_failure: 'شکست هیدرولیکی با تغییر فاصله حل‌شده فرض نمی‌شود.',
  untested_candidate: 'اجرای حل‌گر روی گزینه بعدی، شواهد تصمیم را تغییر می‌دهد.',
};

function dataReadiness(project) {
  const hasVolume = project.volume_m3 != null ||
    (project.flow_m3_s != null && project.injection_days != null);
  return project.thickness_m != null && hasVolume ? 'ورودی پایه آماده تحلیل' : 'داده پایه ناقص';
}

function render() {
  const project = readProject(false, false);
  const fresh = result?.revision === revision ? result.data : null;
  const stale = !!result && !fresh;
  const state = analyzing ? 'در حال تحلیل' : stale ? 'نیازمند محاسبه مجدد' :
    fresh ? (fresh.L2.unverified_inputs.length ? 'تحلیل؛ داده تکمیلی نامعلوم' : 'تحلیل به‌روز') :
      dataReadiness(project);
  $('status').textContent = state;
  $('status').classList.toggle('warn', !fresh || stale || !!fresh?.L2.unverified_inputs.length);
  $('header-data').textContent = state;
  $('header-goal').textContent = goals[project.goal] ?? 'هدف انتخاب نشده';
  $('goal-summary').textContent = `هدف این سری: ${goals[project.goal] ?? 'نامشخص'}`;

  const body = $('decision');
  body.replaceChildren();
  if (!fresh) {
    body.append(el('p', stale
      ? 'ورودی یا سابقه اجرا پس از تحلیل تغییر کرده است. خروجی پیشین فقط برای بازبینی است و مبنای تصمیم فعلی نیست؛ «اجرای تحلیل» را بزنید.'
      : 'ورودی پایه را تکمیل کنید یا نمونه ۴.۷.۱ را بارگذاری و تحلیل کنید.'));
  } else {
    const [title, description] = actions[fresh.action] ?? [
      'اقدام موتور نیازمند بازبینی',
      'شرح فارسی این کد هنوز تعریف نشده است؛ جزئیات فنی و دلیل خام موتور را بررسی کنید.',
    ];
    body.append(el('h3', title, { class: 'action-title' }));
    body.append(el('p', description, { class: 'decision-summary' }));
    if (fresh.next_distance_m != null) {
      const isReference = fresh.action === 'cold_start_shortlist';
      const candidate = el('div', null, { class: `candidate${isReference ? ' reference' : ''}` });
      candidate.append(el('span', isReference ? 'مرجع هندسی، نه محل تأییدشده برای چاه' : 'اقدام بعدی موتور'));
      candidate.append(el('bdi', `${fmt(fresh.next_distance_m)} m`, { dir: 'ltr' }));
      if (fresh.next_layout_id) candidate.append(el('small', `شناسه چیدمان: ${fresh.next_layout_id}`, { dir: 'ltr' }));
      body.append(candidate);
    }
    const driver = fresh.decision_driver ?? {};
    const driverLine = el('div', null, { class: 'driver-line' });
    driverLine.append(el('span', 'محرک تصمیم'), el('strong',
      `${driverOrigin[driver.origin] ?? 'قاعده موتور'} · ${driverFactor[driver.limiting_factor] ?? 'جزئیات در خروجی فنی'}`));
    body.append(driverLine);

    const unknown = fresh.L2.unverified_inputs ?? [];
    const unknownPanel = el('section', null, { class: 'decision-block neutral' });
    unknownPanel.append(el('h4', 'هنوز نامعلوم یا بررسی‌نشده'));
    const unknownList = el('ul');
    if (unknown.length) unknown.forEach(key => unknownList.append(el('li', humanMissing(key))));
    else unknownList.append(el('li', 'ورودی نامعلوم موتور در این تحلیل گزارش نشده است؛ این موضوع به معنی تأیید هیدرولیک یا سایت نیست.'));
    unknownList.append(el('li', 'امکان‌پذیری هیدرولیکی مستقل در موتور محاسبه نمی‌شود.'));
    unknownPanel.append(unknownList);
    body.append(unknownPanel);

    const blocking = fresh.L2.blocking_alerts ?? [];
    if (blocking.length) {
      const panel = el('section', null, { class: 'decision-block blocking' });
      panel.append(el('h4', 'مانع سخت گزارش‌شده'));
      const list = el('ul');
      blocking.forEach(key => list.append(el('li', humanAlert(key))));
      panel.append(list);
      body.append(panel);
    }
    const advisories = [...new Set([...(fresh.L2.advisory_alerts ?? []), ...(fresh.open_advisories ?? [])])];
    if (advisories.length) {
      const panel = el('section', null, { class: 'decision-block advisory' });
      panel.append(el('h4', 'هشدارهای باز؛ مستقل از اقدام فاصله'));
      const list = el('ul');
      advisories.forEach(key => list.append(el('li', humanAlert(key))));
      panel.append(list);
      body.append(panel);
    }
    if (fresh.comparability.non_comparable_runs?.length) {
      body.append(el('p',
        `${fresh.comparability.non_comparable_runs.length} اجرای تاریخی با ورودی فعلی قابل مقایسه نیست و در تصمیم فعال وارد نشده است.`,
        { class: 'decision-block advisory' }));
    }
    const policy = el('div', null, { class: 'policy-strip' });
    policy.append(
      el('span', `وضعیت قاعده سایت: ${siteStatus[fresh.L2.site_viability] ?? 'نامشخص'}`),
      el('span', `کف سیاست: ${fmt(fresh.L2.policy_floor_m)} m`),
      el('span', `هدف سیاست: ${fmt(fresh.L2.policy_target_m)} m`),
      el('span', `آزمون بازتر سیاست: ${fmt(fresh.L2.policy_wider_m)} m`),
    );
    body.append(policy);

    for (const [key, caption] of [
      ['outside_decision_goal_m', 'بیرون از هدف؛ نه شکست مدل'],
      ['excluded_by_land_m', 'خارج از سقف زمین'],
      ['deferred_m', 'موکول‌شده؛ نه ردشده'],
      ['review_m', 'نیازمند بازبینی'],
      ['reported_pass_outside_goal_m', 'پاس گزارش‌شده بیرون از هدف'],
    ]) {
      if (fresh[key]?.length) {
        const line = el('p', null, { class: 'decision-list' });
        line.append(el('strong', `${caption}: `), el('bdi', `${distances(fresh[key])} m`));
        body.append(line);
      }
    }
    if (fresh.evidence_summary.runs_total_supplied) {
      body.append(el('p',
        `${fresh.evidence_summary.runs_total_supplied} اجرا ثبت شده؛ ${fresh.evidence_summary.runs_comparable} اجرای قابل‌مقایسه در تصمیم جاری استفاده شد.`,
        { class: 'muted' }));
    }
    body.append(el('p',
      'پروکسی‌های L1 و بازه‌های heuristic در جدول، غربالگری کالیبره‌نشده‌اند؛ پیش‌بینی، بازه اطمینان آماری یا خروجی حل‌گر نیستند.',
      { class: 'caveat' }));
  }

  $('raw-state').textContent = result
    ? fresh ? 'خروجی خام متناظر با ورودی و سابقه فعلی' : 'خروجی خام قبلی — نیازمند محاسبه مجدد'
    : 'هنوز خروجی موتور وجود ندارد.';
  $('action-code').textContent = result?.data.action ?? '';
  $('raw').textContent = result ? JSON.stringify(result.data, null, 2) : '';
  $('export-analysis').disabled = !fresh;
  renderComparison(project, fresh);
}

const stageLabel = {
  layout_option: 'فهرست مهندس',
  tested_run: 'اجرای ثبت‌شده',
  policy_floor: 'مرجع کف سیاست',
  policy_target: 'مرجع هدف سیاست',
  wider_test: 'مرجع آزمون بازتر',
  constraint_cap: 'مرجع سقف سخت',
  preferred: 'مدنظر مهندس',
};

function renderComparison(project, fresh) {
  const rows = comparison(project, fresh);
  const chart = $('chart');
  const table = $('comparison');
  const legend = $('legend');
  chart.replaceChildren();
  table.replaceChildren();
  legend.replaceChildren();
  const refs = [];
  const role = row => [
    row.reference && 'مرجع هندسی، نه محل تأییدشده',
    row.next && 'اقدام بعدی موتور',
    row.listed && 'فهرست‌شده توسط مهندس',
    row.preferred && 'مدنظر مهندس',
    ...row.roles.map(value => stageLabel[value] ?? value),
  ].filter(Boolean).join(' · ') || 'فقط سابقه اجرا';
  const scope = row => [
    project.land_max_m == null ? 'سقف زمین: تعیین‌نشده' : row.outsideLand ? 'خارج از سقف زمین' : 'در سقف زمین',
    project.decision_max_m == null ? 'سقف هدف: تعیین‌نشده' : row.outsideGoal ? 'بیرون از هدف' : 'در سقف هدف',
    row.stage ? `قاعده هندسی: ${spacing[row.stage.spacing_status] ?? 'نامعلوم'}` : 'قاعده هندسی: محاسبه نشده',
  ].join(' · ');
  const flags = [
    ['○', 'فهرست مهندس'], ['■', 'آزموده‌شده'], ['◆', 'اقدام بعدی موتور'],
    ['△', 'مرجع هندسی'], ['◇', 'مدنظر مهندس'], ['!', 'بیرون از هدف'],
    ['×', 'خارج از سقف زمین'],
  ];
  for (const [icon, label] of flags) legend.append(el('span', `${icon} ${label}`));

  const limits = [
    [project.land_max_m, 'سقف زمین', 'land'],
    [project.decision_max_m, 'سقف هدف پروژه', 'goal'],
    [fresh?.L2.policy_floor_m, 'کف سیاست هندسی', 'policy'],
    [fresh?.L2.policy_target_m, 'هدف سیاست هندسی', 'policy-target'],
    [fresh?.L2.policy_wider_m, 'مرجع بازتر', 'policy-wide'],
  ].filter(([value]) => value != null);
  const bracket = fresh?.tested_thermal_transition_m;
  const values = [...rows.map(row => row.distance), ...limits.map(([value]) => value), ...(bracket ?? [])];
  if (!values.length) {
    chart.append(el('p', 'برای نمایش، هنوز فاصله فهرست‌شده، نتیجه آزموده‌شده یا مرجع موتور وجود ندارد.', { dir: 'rtl' }));
  } else {
    const min = Math.min(...values);
    const max = Math.max(...values);
    const spread = max - min || Math.max(1, max * 0.1);
    const start = Math.max(0, min - spread * 0.12);
    const end = max + spread * 0.12;
    const pos = value => `${(value - start) / (end - start) * 100}%`;
    const axis = el('div', null, {
      class: 'axis', role: 'group',
      'aria-label': 'محور افقی فاصله بر حسب متر؛ مقدار کمتر در سمت چپ',
    });
    chart.append(axis);
    for (let index = 0; index <= 5; index++) {
      const value = start + index * (end - start) / 5;
      const tick = el('span', `${fmt(value)} m`, { class: 'tick', dir: 'ltr' });
      tick.style.left = pos(value);
      axis.append(tick);
    }
    for (const [value, label, type] of limits) {
      const line = el('div', null, { class: `limit ${type}`, 'aria-hidden': 'true' });
      line.style.left = pos(value);
      axis.append(line);
      const caption = el('span', `${label}: ${fmt(value)} m`, {
        class: `limit-caption ${type}`, dir: 'rtl',
      });
      caption.style.left = pos(value);
      axis.append(caption);
    }
    if (bracket) {
      const [lower, upper] = bracket;
      const link = el('div', null, { class: 'bracket', 'aria-hidden': 'true' });
      link.style.left = pos(lower);
      link.style.width = `${(upper - lower) / (end - start) * 100}%`;
      axis.append(link);
      chart.append(el('p',
        `بازه بین دو نتیجه آزموده‌شده: ${fmt(lower)} تا ${fmt(upper)} متر؛ نتیجه داخل بازه نامعلوم است و تأیید یا پاس محسوب نمی‌شود.`,
        { dir: 'rtl', class: 'bracket-caption' }));
    }
    rows.forEach((row, index) => {
      const marker = `${row.listed ? '○' : ''}${row.runs.length ? '■' : ''}${row.next ? '◆' : ''}${row.reference ? '△' : ''}${row.preferred ? '◇' : ''}` || '·';
      const outside = `${row.outsideGoal ? '!' : ''}${row.outsideLand ? '×' : ''}`;
      const results = row.runs.map(run =>
        `${quality[run.quality ?? 'unknown'].slice(0, 1)}/${outcome[run.thermal ?? 'unknown'].slice(0, 1)}/${outcome[run.hydraulic ?? 'unknown'].slice(0, 1)}`,
      ).join(' · ');
      const name = `${fmt(row.distance)} متر${row.layoutId ? `، ${row.layoutId}` : ''}؛ ${role(row)}؛ ${scope(row)}`;
      const button = el('button', `${marker}${outside}${results ? ` ${results}` : ''}`, {
        class: `point${row.next ? ' next' : ''}${row.reference ? ' reference' : ''}`,
        title: name, 'aria-label': name, 'aria-pressed': 'false',
      });
      button.style.left = pos(row.distance);
      button.style.top = `${55 + (index % 4) * 27}px`;
      button.onclick = () => pick(row);
      refs.push([row.key, button]);
      axis.append(button);
    });
    chart.append(el('p',
      'در نتیجه ثبت‌شده، نمادها به‌ترتیب کیفیت اجرا / حرارتی / هیدرولیکی را نشان می‌دهند؛ ؟ یعنی نامعلوم.',
      { class: 'muted', dir: 'rtl' }));
  }

  function pick(row) {
    selected = row.key;
    for (const [key, button] of refs) button.setAttribute('aria-pressed', String(key === selected));
    const details = $('selection');
    details.replaceChildren();
    details.append(el('strong', `${fmt(row.distance)} m${row.layoutId ? ` · ${row.layoutId}` : ''}` , { dir: 'ltr' }));
    details.append(el('p', role(row)));
    details.append(el('p', scope(row), { class: 'muted' }));
    if (row.runs.length) {
      const list = el('ul');
      for (const run of row.runs) {
        list.append(el('li',
          `${quality[run.quality ?? 'unknown']}؛ حرارتی: ${outcome[run.thermal ?? 'unknown']}؛ هیدرولیکی: ${outcome[run.hydraulic ?? 'unknown']}${run.thermal_margin && run.thermal_margin !== 'unknown' ? `؛ حاشیه: ${margin[run.thermal_margin]}` : ''}`,
        ));
      }
      details.append(list);
    } else {
      details.append(el('p', 'برای این چیدمان نتیجه‌ای از مدل بیرونی ثبت نشده است.'));
    }
    if (row.stage) {
      const stage = row.stage;
      details.append(el('p', `شواهد جمع‌بندی‌شده موتور: ${evidence[stage.run_evidence] ?? 'نامعلوم'}`));
      if (stage.eta_proxy_full != null) {
        const band = stage.heuristic_band_full;
        details.append(el('p',
          `پروکسی غربالگری eta: ${fmt(stage.eta_proxy_full)}${band ? ` · بازه heuristic: ${fmt(band[0])} تا ${fmt(band[1])}` : ''}. این مقدار کالیبره‌شده یا پیش‌بینی حل‌گر نیست.`,
          { class: 'caveat' }));
      }
      if (stage.eta_proxy_screen_only != null) {
        details.append(el('p',
          `حساسیت هندسه اسکرین: پروکسی ${fmt(stage.eta_proxy_screen_only)}؛ بازه heuristic ${fmt(stage.heuristic_band_screen_only[0])} تا ${fmt(stage.heuristic_band_screen_only[1])}.`,
          { class: 'caveat' }));
      }
    }
  }

  for (const row of rows) {
    const tr = el('tr');
    const cell = el('td');
    const button = el('button', fmt(row.distance), {
      'aria-pressed': 'false', dir: 'ltr',
      'aria-label': `${fmt(row.distance)} متر${row.layoutId ? `، ${row.layoutId}` : ''}`,
    });
    button.onclick = () => pick(row);
    cell.append(button);
    if (row.layoutId) cell.append(el('small', row.layoutId, { class: 'layout-id', dir: 'ltr' }));
    tr.append(cell, el('td', scope(row)));
    for (const [key, dictionary] of [['quality', quality], ['thermal', outcome], ['hydraulic', outcome]]) {
      const td = el('td');
      if (!row.runs.length) td.textContent = '— بدون نتیجه ثبت‌شده';
      else row.runs.forEach((run, index) => td.append(el('div',
        `${row.runs.length > 1 ? `${index + 1}. ` : ''}${dictionary[run[key] ?? 'unknown']}`)));
      tr.append(td);
    }
    tr.append(el('td', role(row)));
    table.append(tr);
  }
  if (!rows.length) {
    const tr = el('tr');
    tr.append(el('td', 'هنوز چیدمان یا نتیجه آزموده‌شده‌ای وجود ندارد.', { colspan: '6' }));
    table.append(tr);
  }
  const current = rows.find(row => row.key === selected);
  if (current) pick(current);
  else $('selection').replaceChildren();
}

async function api(path, payload) {
  let response;
  try {
    response = await fetch(path, payload === undefined ? {} : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  } catch (error) {
    console.error(error);
    throw new Error('اتصال به موتور برقرار نیست؛ برنامه را از نشانی سرور محلی باز کنید.');
  }
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('سرور محلی پاسخ JSON موتور را برنگرداند.');
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error ?? `خطای موتور (${response.status})`);
  return data;
}

function showEngineError(error) {
  const key = error.message.split(/[: ]/)[0];
  if (Object.hasOwn(fields, key)) {
    fieldError(key, error.message);
    field(key).focus();
  }
  notice(error.message, true);
}

$('project').onsubmit = async event => {
  event.preventDefault();
  notice();
  const token = ++request;
  try {
    const project = readProject();
    const snapshot = revision;
    analyzing = true;
    render();
    const data = await api('/api/analyze', project);
    if (token === request) result = { data, revision: snapshot };
  } catch (error) {
    if (token === request) showEngineError(error);
  } finally {
    if (token === request) {
      analyzing = false;
      render();
    }
  }
};

for (const group of ['base-fields', 'site-fields', 'layout-fields', 'series-fields']) {
  $(group).addEventListener('input', event => {
    if (Object.hasOwn(fields, event.target.id)) fieldError(event.target.id);
    notice();
    markChanged();
  });
}
field('quality').onchange = syncRun;
field('thermal').onchange = syncRun;
$('cancel-run').onclick = resetRun;
$('run-form').onsubmit = event => {
  event.preventDefault();
  notice();
  for (const [id] of groups['run-fields']) fieldError(id);
  let missing = null;
  function check(id, ok, message) {
    fieldError(id, ok ? '' : message);
    if (!ok) missing ??= id;
  }
  let project;
  try {
    project = readProject(true);
  } catch (error) {
    showEngineError(error);
    return;
  }
  check('series_id', !!project.series_id, 'برای ثبت اجرا، شناسه سری را وارد کنید.');
  check('horizon_years', project.horizon_years != null, 'افق بررسی را بر حسب سال وارد کنید.');
  check('thermal_criterion', !!project.criteria, 'معیار حرارتی و هیدرولیکی را وارد کنید.');
  const distance = field('distance_m').valueAsNumber;
  check('distance_m', Number.isFinite(distance) && distance >= 0.001 && distance <= 1e7,
    'فاصله عددی بین ۰٫۰۰۱ و ۱۰٬۰۰۰٬۰۰۰ متر وارد کنید.');
  check('quality', Object.hasOwn(quality, field('quality').value), 'کیفیت اجرا را انتخاب کنید.');
  if (missing) {
    field(missing).focus();
    return;
  }
  if (result?.revision !== revision || !result.data.comparability?.context_fingerprint) {
    notice('برای مهر مقایسه‌پذیری، ابتدا تحلیل ورودی فعلی را اجرا کنید؛ سپس نتیجه بیرونی را ثبت کنید.', true);
    $('analyze').focus();
    return;
  }

  let layoutId = field('layout_id').value.trim();
  const declared = project.layouts ?? [];
  const matches = declared.filter(layout => Math.abs(layout.distance_m - distance) < 1e-6);
  if (matches.length > 1 && !matches.some(layout => layout.layout_id === layoutId)) {
    fieldError('layout_id', 'در این فاصله چند چیدمان وجود دارد؛ شناسه دقیق چیدمان اجراشده را وارد کنید.');
    field('layout_id').focus();
    return;
  }
  if (layoutId && matches.length && !matches.some(layout => layout.layout_id === layoutId)) {
    fieldError('layout_id', 'شناسه واردشده با چیدمان فهرست‌شده در این فاصله مطابقت ندارد.');
    field('layout_id').focus();
    return;
  }
  if (!layoutId && matches.length === 1) layoutId = matches[0].layout_id;

  const qualityValue = field('quality').value;
  const thermal = qualityValue === 'checked' ? field('thermal').value : 'unknown';
  const hydraulic = qualityValue === 'checked' ? field('hydraulic').value : 'unknown';
  const thermalMargin = qualityValue === 'checked' && thermal !== 'unknown'
    ? field('thermal_margin').value : 'unknown';
  const run = {
    ...(editing == null ? {} : model.runs[editing]),
    series_id: project.series_id,
    distance_m: distance,
    quality: qualityValue,
    thermal,
    hydraulic,
    thermal_margin: thermalMargin,
    context_fingerprint: result.data.comparability.context_fingerprint,
    criteria: project.criteria,
    model_version: project.model_version ?? null,
    horizon_years: project.horizon_years,
    volume_m3: project.volume_m3 ?? project.flow_m3_s * project.injection_days * 86400 * (project.load_factor ?? 1),
    thickness_m: project.thickness_m,
    injection_c: project.injection_c ?? null,
    ambient_c: project.ambient_c ?? null,
    medium: project.medium ?? 'unknown',
  };
  if (layoutId) run.layout_id = layoutId;
  else delete run.layout_id;
  if (editing == null) model.runs.push(run);
  else model.runs[editing] = run;
  selected = layoutId ? `${layoutId}` : `dist:${distance}`;
  resetRun();
  markChanged();
  renderHistory();
  notice('نتیجه بیرونی در سری فعال ثبت شد؛ خروجی تحلیل قبلی اکنون نیازمند محاسبه مجدد است.');
};

function renderArchives() {
  $('archive').parentElement.hidden = !archives.length;
  $('archive').replaceChildren(el('option', 'انتخاب سری دیگر…', { value: '' }));
  archives.forEach((project, index) => $('archive').append(
    el('option', project.series_id || `سری ${index + 1}`, { value: index }),
  ));
}

$('new-series').onclick = () => {
  try {
    const current = readProject(true, false);
    let index = archives.length + 1;
    while ([current, ...archives].some(project => project.series_id === `series-${index}`)) index++;
    archives.push(current);
    hydrate(newSeries(current, `series-${index}`));
    field('series_id').focus();
    notice('سری تازه ساخته شد؛ اجراهای سری پیشین در آن وارد نمی‌شوند. فرض روند محلی خاموش است.');
  } catch (error) {
    showEngineError(error);
  }
};
$('archive').onchange = () => {
  if (!$('archive').value) return;
  try {
    const current = readProject(true, false);
    const [next] = archives.splice(Number($('archive').value), 1);
    archives.push(current);
    hydrate(next);
    notice('سری فعال تغییر کرد؛ سابقه سری دیگر در تصمیم این سری وارد نمی‌شود.');
  } catch (error) {
    showEngineError(error);
    renderArchives();
  }
};

$('add-preferred').onclick = () => {
  try {
    const project = readProject(true, false);
    if (project.preferred_m == null) {
      fieldError('preferred_m', 'ابتدا فاصله مدنظر را وارد کنید.');
      field('preferred_m').focus();
      return;
    }
    if (project.layout_options_m?.includes(project.preferred_m) ||
      project.layouts?.some(layout => layout.distance_m === project.preferred_m)) {
      notice('این فاصله از قبل در فهرست مهندس وجود دارد.');
      return;
    }
    if (!confirm(`تأیید می‌کنید فاصله ${fmt(project.preferred_m)} متر به‌عنوان چیدمان قابل بررسی افزوده شود؟`)) return;
    if (project.layouts?.length) {
      let id = project.preferred_layout_id || `engineer-added-${fmt(project.preferred_m).replace(/\./g, '-')}`;
      let suffix = 2;
      while (project.layouts.some(layout => layout.layout_id === id)) id = `engineer-added-${fmt(project.preferred_m).replace(/\./g, '-')}-${suffix++}`;
      project.layouts.push({ layout_id: id, distance_m: project.preferred_m });
      set('layouts_json', JSON.stringify(project.layouts, null, 2));
    } else {
      const options = project.layout_options_m ?? [];
      options.push(project.preferred_m);
      set('layout_options_m', options.join(', '));
    }
    markChanged();
    notice('فاصله پس از تأیید صریح به فهرست چیدمان‌های قابل بررسی افزوده شد.');
  } catch (error) {
    showEngineError(error);
  }
};

function switchProject(project) {
  request++;
  analyzing = false;
  result = null;
  archives = [];
  hydrate(project);
  notice();
}

function confirmReplace() {
  const current = readProject(false, false);
  return !(model.runs.length || archives.length || current.thickness_m != null) ||
    confirm('پروژه فعلی و سری‌های این نشست جایگزین شوند؟ در صورت نیاز ابتدا خروجی JSON بگیرید.');
}

$('empty').onclick = () => {
  if (confirmReplace()) switchProject(empty());
};
$('sample').onclick = async () => {
  if (!confirmReplace()) return;
  const snapshot = revision;
  try {
    const sample = await api('/api/sample');
    if (snapshot !== revision) {
      notice('ورودی در این فاصله تغییر کرده؛ برای جایگزینی، بارگذاری نمونه را دوباره بزنید.');
      return;
    }
    switchProject({ ...sample, workbench_synthetic: true });
  } catch (error) {
    showEngineError(error);
  }
};
$('import').onclick = () => $('file').click();
$('file').onchange = async () => {
  const file = $('file').files[0];
  $('file').value = '';
  if (!file || !confirmReplace()) return;
  try {
    const project = parseProject(await file.text());
    const enumFields = ['goal', 'profile', 'start_bias', 'medium'];
    const validEnums = {
      goal: ['first_acceptable', 'meet_spacing_goal', 'shortest_listed'],
      profile: ['conservative', 'balanced', 'space_constrained'],
      start_bias: ['neutral', 'wider', 'shorter'],
      medium: ['unknown', 'porous', 'fractured'],
    };
    for (const id of enumFields) {
      if (project[id] != null && !validEnums[id].includes(project[id])) throw new Error(`${id}: مقدار ناشناخته است.`);
    }
    for (const id of ['assume_local_thermal_order', 'strict_comparability', 'allow_below_policy_floor']) {
      if (project[id] != null && typeof project[id] !== 'boolean') throw new Error(`${id}: باید درست یا نادرست باشد.`);
    }
    if (project.volume_m3 != null && (project.flow_m3_s != null || project.injection_days != null || project.load_factor != null)) {
      throw new Error('JSON باید حجم یا مسیر دبی و روزها را داشته باشد، نه هر دو.');
    }
    if (project.decision_max_m != null && project.goal !== 'meet_spacing_goal') {
      throw new Error('سقف هدف فقط برای هدف رسیدن به فاصله هدف معتبر است.');
    }
    switchProject(project);
    notice('ورودی JSON نسخه ۴.۷.۱ بارگذاری شد؛ خروجی تحلیل قبلی وارد نشده است.');
  } catch (error) {
    notice(`ورود JSON انجام نشد: ${error.message}`, true);
  }
};

function download(name, data) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
  const link = el('a', null, { href: url, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
$('export').onclick = () => {
  try {
    download('ates-bcos-4.7.1-project.json', readProject(true, false));
  } catch (error) {
    showEngineError(error);
  }
};
$('export-analysis').onclick = () => {
  if (result?.revision === revision) download('ates-bcos-4.7.1-analysis.json', result.data);
};

hydrate(empty());
