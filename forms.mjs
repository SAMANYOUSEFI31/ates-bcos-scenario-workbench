import { FIELDS, SECTIONS, SELECT_DEFAULT, h, kindOf, ltr, pill } from './ui.mjs';
import { failCause, fa, goals, message, num, outcome, quality } from './vocab.mjs';

const fmt = value => (value == null ? '' : String(value));

function shell(key, spec, ctx, control, wide = false) {
  const error = ctx.errors.get(key);
  const help = spec.help ?? null;
  const unit = key === 'metric_limit' || key === 'metric_scale' ? (ctx.project.metric_unit || '') : spec.unit;
  return h('div', { class: `field${wide ? ' wide' : ''}${error ? ' has-error' : ''}`, 'data-field': key },
    kindOf(spec) === 'bool' ? null : h('label', { for: `f-${key}`, class: 'field-label' },
      h('span', null, spec.label), unit ? h('bdi', { class: 'unit', dir: 'ltr' }, unit) : null),
    control,
    help ? h('small', { id: `f-${key}-help`, class: 'help' }, help) : null,
    h('small', { id: `f-${key}-err`, class: 'error', role: 'alert', hidden: !error }, error ?? ''));
}

function described(key, spec) {
  return [spec.help ? `f-${key}-help` : null, `f-${key}-err`].filter(Boolean).join(' ');
}

export function fieldNode(key, ctx) {
  const spec = FIELDS[key];
  const kind = kindOf(spec);
  const value = ctx.project[key];
  const base = { id: `f-${key}`, 'data-key': key, 'aria-describedby': described(key, spec), 'aria-invalid': ctx.errors.has(key) ? 'true' : null };
  if (kind === 'number') {
    const placeholder = spec.engineDefault ? `پیش‌فرض موتور: ${spec.engineDefault}` : 'نامعلوم';
    return shell(key, spec, ctx, h('input', {
      ...base, type: 'text', inputmode: 'decimal', dir: 'ltr', autocomplete: 'off', spellcheck: 'false',
      value: ctx.drafts.has(key) ? ctx.drafts.get(key) : fmt(value), placeholder, required: spec.required || null,
    }));
  }
  if (kind === 'select') {
    const current = value ?? SELECT_DEFAULT[key] ?? '';
    return shell(key, spec, ctx, h('select', base,
      Object.entries(spec.options).map(([optValue, label]) => h('option', { value: optValue, selected: String(current) === optValue }, label))));
  }
  if (kind === 'segmented') {
    const current = String(value ?? SELECT_DEFAULT[key]);
    return shell(key, spec, ctx, h('div', { class: 'segmented', role: 'radiogroup', 'aria-label': spec.label, id: `f-${key}` },
      Object.entries(spec.options).map(([optValue, label]) => h('label', null,
        h('input', { type: 'radio', name: key, value: optValue, 'data-key': key, checked: current === optValue }),
        h('span', null, label)))));
  }
  if (kind === 'bool') {
    return shell(key, spec, ctx, h('label', { class: `switch${spec.danger ? ' danger' : ''}` },
      h('input', { ...base, type: 'checkbox', role: 'switch', checked: value === true }),
      h('span', { class: 'track', 'aria-hidden': 'true' }),
      h('span', { class: 'switch-label' }, spec.label)), true);
  }
  if (kind === 'textarea') {
    const area = h('textarea', { ...base, rows: 3, dir: spec.ltr ? 'ltr' : 'auto', placeholder: spec.placeholder ?? null }, fmt(value));
    if (key === 'criteria') {
      return shell(key, spec, ctx, h('div', { class: 'stack-sm' }, area, h('div', { class: 'preset-row' }, h('button', { type: 'button', class: 'chip-button', 'data-build-criteria': '1' }, 'ساخت خودکار متن معیار از حدود تعریف‌شده'))), true);
    }
    return shell(key, spec, ctx, area, true);
  }
  if (kind === 'goal') {
    const current = value ?? SELECT_DEFAULT.goal;
    return shell(key, spec, ctx, h('div', { class: 'goal-cards', role: 'radiogroup', 'aria-label': spec.label, id: `f-${key}` },
      Object.entries(goals).map(([goal, [title, text]]) => h('label', { class: 'goal-card' },
        h('input', { type: 'radio', name: 'goal', value: goal, 'data-key': 'goal', checked: current === goal }),
        h('strong', null, title), h('span', null, text), h('code', { dir: 'ltr' }, goal)))), true);
  }
  return shell(key, spec, ctx, h('input', {
    ...base, type: 'text', dir: spec.ltr ? 'ltr' : 'auto', value: fmt(value), placeholder: spec.placeholder ?? (spec.engineDefault ? `پیش‌فرض موتور: ${spec.engineDefault}` : null),
  }));
}

function volumeSwitch(ctx) {
  return h('div', { class: 'field wide' },
    h('span', { class: 'field-label' }, h('span', null, 'روش تعریف حجم ذخیره')),
    h('div', { class: 'segmented', role: 'radiogroup', 'aria-label': 'روش تعریف حجم ذخیره' },
      [['volume', 'حجم فصلی'], ['flow', 'دبی × روزهای تزریق']].map(([mode, label]) => h('label', null,
        h('input', { type: 'radio', name: 'volume-mode', value: mode, 'data-volume-mode': mode, checked: ctx.volumeMode === mode }),
        h('span', null, label)))),
    h('small', { class: 'help' }, 'موتور فقط یکی از دو مسیر را می‌پذیرد؛ با تعویض، مقادیر مسیر دیگر پاک می‌شود.'));
}

function visible(key, ctx) {
  if (key === 'volume_m3') return ctx.volumeMode === 'volume';
  if (['flow_m3_s', 'injection_days', 'load_factor'].includes(key)) return ctx.volumeMode === 'flow';
  if (key === 'decision_max_m') return (ctx.project.goal ?? SELECT_DEFAULT.goal) === 'meet_spacing_goal';
  if (key === 'grid_step_m') return ctx.layoutMode === 'continuous';
  return true;
}

export function layoutsEditor(ctx) {
  const mode = ctx.layoutMode;
  const modes = [
    ['continuous', 'جست‌وجوی پیوسته', 'فهرستی ندارید؛ موتور فاصله و پنجره مناسب را خودش پیشنهاد می‌کند.'],
    ['simple', 'فهرست فاصله‌ها', 'فاصله‌هایی که در نقشه قابل اجرا می‌دانید.'],
    ['structured', 'چیدمان‌های شناسه‌دار', 'برای جهت یا کریدورهای متفاوت در فاصله یکسان.'],
  ];
  const error = ctx.errors.get('@layouts');
  const body = [];
  if (mode === 'simple') {
    const list = ctx.project.layout_options_m ?? [];
    body.push(h('label', { class: 'field-label', for: 'f-layout_options_m' }, h('span', null, 'فاصله‌های قابل بررسی'), h('bdi', { class: 'unit', dir: 'ltr' }, 'm')),
      h('input', {
        id: 'f-layout_options_m', 'data-layout-list': '1', dir: 'ltr', type: 'text', autocomplete: 'off',
        value: ctx.drafts.get('@layouts') ?? list.join(', '), placeholder: '130, 140, 150, 160', 'aria-describedby': 'f-layouts-err',
      }),
      list.length ? h('div', { class: 'chip-row' }, [...list].sort((p, q) => p - q).map(value => h('span', { class: 'chip', dir: 'ltr' }, `${num(value)} m`))) : null);
  } else if (mode === 'structured') {
    const rows = ctx.project.layouts ?? [];
    body.push(h('div', { class: 'table-wrap' }, h('table', { class: 'edit-table' },
      h('thead', null, h('tr', null, h('th', null, 'شناسه چیدمان'), h('th', null, 'کریدور (اختیاری)'), h('th', null, 'فاصله (m)'), h('th', null, h('span', { class: 'sr-only' }, 'حذف')))),
      h('tbody', null, rows.length ? rows.map((row, index) => h('tr', null,
        h('td', null, h('input', { type: 'text', dir: 'ltr', value: fmt(row.layout_id), 'data-layout-row': index, 'data-layout-prop': 'layout_id', 'aria-label': `شناسه چیدمان ${index + 1}` })),
        h('td', null, h('input', { type: 'text', dir: 'ltr', value: fmt(row.corridor_id), placeholder: 'از پیشوند شناسه', 'data-layout-row': index, 'data-layout-prop': 'corridor_id', 'aria-label': `کریدور ${index + 1}` })),
        h('td', null, h('input', { type: 'text', dir: 'ltr', inputmode: 'decimal', value: fmt(row.distance_m), 'data-layout-row': index, 'data-layout-prop': 'distance_m', 'aria-label': `فاصله ${index + 1}` })),
        h('td', null, h('button', { type: 'button', class: 'icon-button', 'data-layout-remove': index, 'aria-label': `حذف چیدمان ${index + 1}` }, '×'))))
        : h('tr', null, h('td', { colspan: 4, class: 'muted' }, 'هنوز چیدمانی تعریف نشده است.'))))),
    h('button', { type: 'button', 'data-layout-add': '1' }, '+ افزودن چیدمان'),
    h('small', { class: 'help' }, 'اگر کریدور خالی بماند، موتور آن را از پیشوند شناسه (مثلاً NS در NS-140) می‌سازد.'));
  } else {
    body.push(h('p', { class: 'muted' }, 'موتور از لنگر فیزیکی شروع می‌کند و پس از هر اجرا فاصله بعدی را در بازه پیوسته پیشنهاد می‌دهد. برای گام‌های گرد، «گام یکنواخت شبکه» را در برنامه آزمون تنظیم کنید.'));
  }
  return h('div', { class: 'field wide' },
    h('div', { class: 'mode-cards', role: 'radiogroup', 'aria-label': 'نوع گزینه‌های چیدمان' },
      modes.map(([value, title, text]) => h('label', { class: 'mode-card' },
        h('input', { type: 'radio', name: 'layout-mode', value, 'data-layout-mode': value, checked: mode === value }),
        h('strong', null, title), h('span', null, text)))),
    ...body,
    h('small', { id: 'f-layouts-err', class: 'error', role: 'alert', hidden: !error }, error ?? ''));
}

function baselineInfo(ctx) {
  const p = ctx.project;
  const stamped = p.baseline_context_fingerprint;
  return h('div', { class: 'field wide baseline' },
    h('span', { class: 'field-label' }, h('span', null, 'مبنای مهرشده پروژه')),
    stamped
      ? h('p', null, pill('ثبت شده', 'ok'), ' ', ltr(stamped, 'code ltr'), ' — پس از تغییر فیزیک یا معیار، اجراهای بدون مهر فردی قرنطینه می‌شوند.')
      : h('p', { class: 'muted' }, 'هنوز مهری ثبت نشده است. پس از ثبت اجراها، «مهر شرایط فعلی» را در دفتر اجراها بزنید.'));
}

export function renderForm(root, page, ctx) {
  for (const group of SECTIONS[page]) {
    const fields = [];
    for (const key of group.fields ?? []) {
      if (key === '@volume') fields.push(volumeSwitch(ctx));
      else if (visible(key, ctx)) fields.push(fieldNode(key, ctx));
    }
    if (group.title === '\u0634\u0627\u062e\u0635 \u06a9\u0645\u0651\u06cc \u062d\u0631\u0627\u0631\u062a\u06cc') fields.unshift(h('div', { class: 'field wide preset-bar' }, h('span', { class: 'muted preset-label' }, '\u0627\u0646\u062a\u062e\u0627\u0628 \u0633\u0631\u06cc\u0639 \u0642\u0627\u0644\u0628 \u0634\u0627\u062e\u0635:'), h('div', { class: 'preset-row' }, [['dT', '\u0642\u0627\u0644\u0628 \u0646\u0641\u0648\u0630 \u062d\u0631\u0627\u0631\u062a\u06cc (\u0394T \u2264 K)'], ['eta', '\u0642\u0627\u0644\u0628 \u0628\u0627\u0632\u062f\u0647 \u0628\u0627\u0632\u06cc\u0627\u0641\u062a (\u03b7 \u2265 ratio)'], ['Text', '\u0642\u0627\u0644\u0628 \u062f\u0645\u0627\u06cc \u0627\u0633\u062a\u062e\u0631\u0627\u062c (T \u2265 C)'], ['none', '\u0641\u0642\u0637 \u067e\u0627\u0633 / \u0631\u062f \u062f\u0633\u062a\u06cc']].map(([code, label]) => h('button', { type: 'button', class: 'chip-button', 'data-metric-preset': code }, label)))));
    if (group.custom === 'layouts') fields.push(layoutsEditor(ctx));
    if (group.custom === 'baseline') fields.push(baselineInfo(ctx));
    root.append(h('fieldset', { class: `group${group.wide ? ' wide' : ''}` },
      h('legend', null, group.title, group.tag ? h('span', { class: 'tag' }, group.tag) : null),
      group.note ? h('p', { class: 'group-note' }, group.note) : null,
      h('div', { class: 'fields' }, fields)));
  }
}

function segmentedRun(key, label, options, value, disabled) {
  return h('div', { class: 'field' },
    h('span', { class: 'field-label', id: `r-${key}-label` }, h('span', null, label)),
    h('div', { class: `segmented outcome${disabled ? ' is-disabled' : ''}`, role: 'radiogroup', 'aria-labelledby': `r-${key}-label`, id: `r-${key}` },
      Object.entries(options).map(([optValue, [text, icon]]) => h('label', { 'data-tone': optValue },
        h('input', { type: 'radio', name: `run-${key}`, value: optValue, 'data-run': key, checked: value === optValue, disabled }),
        h('span', null, h('b', { 'aria-hidden': 'true' }, icon), text)))));
}

export function runFields(ctx) {
  const d = ctx.runDraft;
  const p = ctx.project;
  const checked = d.quality === 'checked';
  const spec = p.metric_limit != null && p.pass_if ? p : null;
  const err = key => ctx.runErrors.get(key);
  const input = (key, label, unit, attrs, help) => h('div', { class: `field${err(key) ? ' has-error' : ''}` },
    h('label', { class: 'field-label', for: `r-${key}` }, h('span', null, label), unit ? h('bdi', { class: 'unit', dir: 'ltr' }, unit) : null),
    h('input', { id: `r-${key}`, 'data-run': key, type: 'text', dir: 'ltr', autocomplete: 'off', value: fmt(d[key]), 'aria-describedby': `r-${key}-help r-${key}-err`, 'aria-invalid': err(key) ? 'true' : null, ...attrs }),
    help ? h('small', { class: 'help', id: `r-${key}-help` }, help) : null,
    h('small', { class: 'error', id: `r-${key}-err`, role: 'alert', hidden: !err(key) }, err(key) ?? ''));
  const definedLayouts = (p.layouts ?? []).filter(row => String(row.layout_id ?? '').trim());
  const layoutIds = definedLayouts.map(row => row.layout_id);
  const corridors = [...new Set((p.layouts ?? []).map(row => row.corridor_id).filter(Boolean))];
  return h('div', { class: 'run-grid' },
    definedLayouts.length ? h('div', { class: 'field run-wide' }, h('label', { class: 'field-label', for: 'r-layout-pick' }, h('span', null, 'انتخاب سریع چیدمان تعریف‌شده')), h('select', { id: 'r-layout-pick', 'data-run-layout-pick': '1' }, h('option', { value: '', selected: !d.layout_id }, '— انتخاب چیدمان (فاصله و کریدور خودکار پر می‌شود) —'), ...definedLayouts.map(row => h('option', { value: row.layout_id, selected: d.layout_id === row.layout_id }, `${row.layout_id}${Number.isFinite(row.distance_m) ? ` ? ${num(row.distance_m)} m` : ''}`)))) : null,
    input('distance_m', 'فاصله آزموده‌شده', 'm', { inputmode: 'decimal', required: true }),
    input('layout_id', 'شناسه چیدمان', null, { list: 'run-layout-ids', placeholder: layoutIds.length ? 'از فهرست انتخاب کنید' : 'اختیاری' },
      layoutIds.length ? 'برای چیدمان‌های هم‌فاصله، شناسه لازم است.' : null),
    h('datalist', { id: 'run-layout-ids' }, layoutIds.map(id => h('option', { value: id }))),
    input('corridor_id', 'کریدور', null, { list: 'run-corridors', placeholder: 'اختیاری' }),
    h('datalist', { id: 'run-corridors' }, corridors.map(id => h('option', { value: id }))),
    h('div', { class: 'run-wide' }, segmentedRun('quality', 'کیفیت اجرا', quality, d.quality, false)),
    segmentedRun('thermal', 'نتیجه حرارتی', outcome, checked ? d.thermal : 'unknown', !checked),
    segmentedRun('hydraulic', 'نتیجه هیدرولیکی', outcome, checked ? d.hydraulic : 'unknown', !checked),
    h('div', { class: 'field run-wide', id: 'r-fail-cause-wrap', hidden: !(checked && (d.thermal === 'fail' || (d.thermal === 'unknown' && p.metric_limit != null && p.pass_if && Number.isFinite(Number(d.metric_value)) && String(d.metric_value ?? '').trim() !== '' && (p.pass_if === 'lte' ? Number(Number(d.metric_value).toPrecision(12)) > Number(Number(p.metric_limit).toPrecision(12)) : Number(Number(d.metric_value).toPrecision(12)) < Number(Number(p.metric_limit).toPrecision(12)))))) },
      h('label', { class: 'field-label', for: 'r-thermal_fail_cause' }, h('span', null, 'علت رد حرارتی')),
      h('select', { id: 'r-thermal_fail_cause', 'data-run': 'thermal_fail_cause' },
        Object.entries(failCause).map(([value, label]) => h('option', { value, selected: d.thermal_fail_cause === value }, label))),
      h('small', { class: 'help' }, 'اگر رد به‌دلیل چاه همسایه یا مرز بیرونی است، آن را مشخص کنید تا موتور روند فاصله را اشتباه برداشت نکند.'),
    input('metric_value', spec ? `مقدار ${p.metric_name || 'شاخص حرارتی'}` : 'مقدار شاخص حرارتی', spec ? p.metric_unit : null,
      { inputmode: 'decimal', disabled: !checked || !spec },
      spec ? `حد: ${p.pass_if === 'lte' ? '≤' : '≥'} ${num(p.metric_limit)} ${p.metric_unit ?? ''}. اگر نتیجه حرارتی «نامعلوم» بماند، موتور آن را از این مقدار داوری می‌کند.`
        : 'برای ثبت مقدار کمّی، ابتدا حد و شرط پاس را در «معیار و سری» تعریف کنید.'),
    input('drawdown_m', 'افت ثبت‌شده', 'm', { inputmode: 'decimal', disabled: !checked },
      p.drawdown_limit_m != null ? `حد افت: ${num(p.drawdown_limit_m)} m. اگر نتیجه هیدرولیکی «نامعلوم» بماند، موتور آن را از این مقدار داوری می‌کند.`
        : 'بدون حد افت پروژه، فقط به‌عنوان داده خام نگه داشته می‌شود.'),
    h('div', { class: 'field run-wide' },
      h('label', { class: 'field-label', for: 'r-note' }, h('span', null, 'یادداشت'), h('span', { class: 'unit' }, 'فقط برای شما')),
      h('textarea', { id: 'r-note', 'data-run': 'note', rows: 2, dir: 'auto', placeholder: 'مثلاً نام فایل مدل، دوره بحرانی یا مشاهده خاص' }, fmt(d.note))),
    !checked ? h('p', { class: 'run-wide hint' }, 'اجرای نامعتبر یا بررسی‌نشده نتیجه پاس/رد یا مقدار کمّی نمی‌پذیرد؛ موتور آن را «حل‌نشده» در نظر می‌گیرد، نه شکست.') : null));
}

export function historyTable(ctx) {
  const runs = ctx.project.runs ?? [];
  if (!runs.length) {
    return h('div', { class: 'empty small' }, h('h3', null, 'هنوز اجرایی ثبت نشده'),
      h('p', null, 'پس از اجرای مدل در فاصله پیشنهادی، نتیجه را در فرم ثبت کنید.'));
  }
  const nc = new Map((ctx.fresh?.comparability?.non_comparable_runs ?? []).map(item => [item.run_index, item]));
  const stampOf = run => (run.context_fingerprint || (run.physics_fingerprint && run.criteria_fingerprint));
  const outcomeCell = (value, extra) => h('td', null, h('span', { class: 'outcome-tag', 'data-tone': value ?? 'unknown' }, outcome[value ?? 'unknown'][1], ' ', outcome[value ?? 'unknown'][0]), extra);
  return h('div', { class: 'table-wrap' }, h('table', { class: 'data-table runs' },
    h('thead', null, h('tr', null,
      ['#', 'فاصله', 'چیدمان', 'کیفیت', 'حرارتی', 'هیدرولیکی', 'مهر', 'در تحلیل', 'یادداشت', ''].map((text, idx) => h('th', { scope: 'col', class: idx < 2 ? 'num' : null }, text)))),
    h('tbody', null, runs.map((run, index) => {
      const quarantined = nc.get(index);
      const otherSeries = run.series_id !== ctx.project.series_id;
      let status = h('span', { class: 'muted' }, ctx.fresh ? 'به کار رفته' : '—');
      if (quarantined) status = h('details', { class: 'reasons' }, h('summary', null, pill('کنار گذاشته', 'warn')),
        h('ul', null, quarantined.reasons.map(reason => h('li', null, message(reason) ?? ltr(reason)))));
      else if (ctx.fresh) status = pill('در تصمیم', 'ok');
      return h('tr', { class: ctx.editingRun === index ? 'editing' : null },
        h('td', { class: 'num' }, fa(index + 1)),
        h('td', { dir: 'ltr', class: 'num' }, `${num(run.distance_m)} m`),
        h('td', null, run.layout_id ? ltr(run.layout_id) : '—', run.corridor_id ? h('small', { class: 'muted', dir: 'ltr' }, ` ${run.corridor_id}`) : null,
          otherSeries ? pill(`سری ${run.series_id ?? '—'}`, 'neutral', { dir: 'auto' }) : null),
        h('td', null, quality[run.quality ?? 'unknown'][0]),
        outcomeCell(run.thermal, [run.metric_value != null ? h('small', { dir: 'ltr' }, ` ${num(run.metric_value)}`) : null,
          run.thermal_fail_cause && run.thermal_fail_cause !== 'unknown' ? h('small', null, ` · ${failCause[run.thermal_fail_cause]}`) : null]),
        outcomeCell(run.hydraulic, run.drawdown_m != null ? h('small', { dir: 'ltr' }, ` ${num(run.drawdown_m)} m`) : null),
        h('td', null, stampOf(run) ? pill('مهرشده', 'ok', { title: run.context_fingerprint ?? '' }) : pill('بدون مهر', 'neutral')),
        h('td', null, status),
        h('td', { class: 'note-cell' }, run.note ? h('span', { title: run.note }, run.note) : h('span', { class: 'muted' }, '—')),
        h('td', { class: 'row-actions' },
          h('button', { type: 'button', class: 'ghost', 'data-run-edit': index, 'aria-label': `ویرایش اجرای ${index + 1}` }, 'ویرایش'),
          h('button', { type: 'button', class: 'ghost danger-text', 'data-run-delete': index, 'aria-label': `حذف اجرای ${index + 1}` }, 'حذف')));
    }))));
}
