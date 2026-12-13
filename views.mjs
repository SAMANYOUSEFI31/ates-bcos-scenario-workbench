import { card, code, empty, h, ltr, pill } from './ui.mjs';
import { distanceMap, LEGEND, legendIcon, proxyCharts, slotFor } from './charts.mjs';
import {
  actions, evidence, fa, fieldNames, goals, hydraulicStatus, lever, limiting, message, num,
  origins, outcome, profiles, quality, roles, spacing, stageLabels, translateMeasurement, translateWhatChanges,
  validity, viability, voiStatus,
} from './vocab.mjs';

const m = value => (Number.isFinite(value) ? `${num(value)} m` : '—');
const explicitId = id => !!id && !/^(dist:|shortlist:|preferred:)|:dist:/.test(id);

function engineText(codeText) {
  const text = message(codeText);
  return text
    ? h('li', null, text, h('small', { class: 'raw-code', dir: 'ltr' }, codeText))
    : h('li', null, h('span', { class: 'untranslated' }, 'پیام موتور: '), ltr(codeText));
}

function staleNote(stale) {
  return stale ? h('div', { class: 'stale-note', role: 'note' },
    h('strong', null, 'نتیجه قدیمی'), ' ورودی‌ها پس از این تحلیل تغییر کرده‌اند؛ این نمایش فقط برای مرور است. «اجرای تحلیل» را بزنید.') : null;
}

export function contextChips(project, analysis) {
  const goal = project.goal ?? 'first_acceptable';
  const mode = analysis?.search_mode ?? null;
  return [
    pill(goals[goal]?.[0] ?? goal, 'info'),
    mode ? pill(mode === 'continuous' ? 'جست‌وجوی پیوسته' : 'گزینه‌های فهرست‌شده', 'neutral') : null,
    pill(`پروفایل ${profiles[project.profile ?? 'balanced'] ?? project.profile}`, 'neutral'),
    project.series_id ? pill(`سری ${project.series_id}`, 'neutral', { dir: 'auto' }) : null,
  ];
}

function slotCard(a, slot, ctx) {
  const [spLabel, spTone] = spacing[slot.spacing_status] ?? [slot.spacing_status, 'neutral'];
  const reference = a.action === 'cold_start_shortlist';
  return h('div', { class: `slot${slot.slot === 1 ? ' primary-slot' : ''}` },
    h('span', { class: 'slot-label' }, `اجرای ${fa(slot.slot)} · ${roles[slot.role] ?? slot.role}`),
    h('strong', { class: 'slot-distance', dir: 'ltr' }, num(slot.distance_m), h('small', null, ' m')),
    h('span', { class: 'slot-meta' },
      explicitId(slot.layout_id) ? ltr(slot.layout_id) : null,
      slot.corridor_id && slot.corridor_id !== 'default' ? ltr(`corridor ${slot.corridor_id}`) : null),
    h('span', { class: 'slot-pills' },
      pill(spLabel, spTone),
      slot.is_diagnostic_below_policy_floor ? pill('تشخیصی، زیر کف سیاست', 'warn') : null,
      reference ? pill('مرجع فیزیکی، نه محل تأییدشده چاه', 'warn') : null),
    h('button', { type: 'button', class: slot.slot === 1 ? 'primary' : '', onclick: () => ctx.prefill(slot) },
      `ثبت نتیجه اجرای ${fa(slot.slot)}`));
}

function hero(a, ctx) {
  const [title, desc] = actions[a.action] ?? [a.action, 'شرح فارسی برای این کد اقدام ثبت نشده است؛ متن اصلی موتور در کارت «چرا؟» آمده است.'];
  const driver = a.decision_driver ?? {};
  const [vLabel, vTone] = validity[driver.validity_status] ?? [driver.validity_status ?? '—', 'neutral'];
  const slots = a.batch_plan?.length ? a.batch_plan
    : (a.next_distance_m != null ? [{ slot: 1, role: 'primary_probe', distance_m: a.next_distance_m, layout_id: a.next_layout_id, corridor_id: a.next_corridor_id, spacing_status: null }] : []);
  const body = slots.length
    ? h('div', { class: 'slots' }, slots.map(slot => slotCard(a, slot, ctx)))
    : h('div', { class: 'no-test' },
      h('strong', null, 'آزمون فاصله تازه‌ای پیشنهاد نمی‌شود.'),
      a.shortest_reported_pass_m != null
        ? h('p', null, 'کوتاه‌ترین پاس گزارش‌شده در محدوده: ', ltr(m(a.shortest_reported_pass_m)),
          explicitId(a.shortest_reported_pass_layout_id) ? [' · ', ltr(a.shortest_reported_pass_layout_id)] : null, ' — این بهینه سراسری یا تأیید سایت نیست.')
        : null,
      a.out_of_envelope_reported_pass_m != null
        ? h('p', { class: 'warn-text' }, 'پاس ثبت‌شده در ', ltr(m(a.out_of_envelope_reported_pass_m)), ' خارج از پوشش مدل است و گواهی معتبر نیست.') : null);
  const notes = [];
  if (a.recommended_window_m) notes.push(h('li', null, 'پنجره قابل‌قبول برای این اجرا: ', ltr(`${num(a.recommended_window_m[0])} – ${num(a.recommended_window_m[1])} m`)));
  if (a.tested_thermal_transition_m) notes.push(h('li', null, 'بازه بین دو نتیجه آزموده‌شده: ', ltr(`${num(a.tested_thermal_transition_m[0])} – ${num(a.tested_thermal_transition_m[1])} m`), '؛ داخل این بازه نامعلوم است.'));
  return h('section', { class: 'card hero', 'aria-labelledby': 'hero-title' },
    h('div', { class: 'hero-text' },
      h('div', { class: 'hero-top' }, pill(vLabel, vTone), h('span', { class: 'action-code', dir: 'ltr' }, a.action)),
      h('h2', { id: 'hero-title', class: 'hero-title' }, title),
      h('p', { class: 'hero-desc' }, desc),
      notes.length ? h('ul', { class: 'hero-notes' }, notes) : null,
      h('div', { class: 'hero-links' },
        h('button', { type: 'button', class: 'ghost', onclick: () => ctx.go('compare') }, 'دیدن روی نقشه فاصله'),
        h('button', { type: 'button', class: 'ghost', onclick: () => ctx.go('evidence') }, 'اعتبار شواهد'))),
    body);
}

function driverCard(a) {
  const d = a.decision_driver ?? {};
  const row = (label, value) => [h('dt', null, label), h('dd', null, value)];
  return card('چرا این تصمیم؟', {},
    h('dl', { class: 'facts' },
      row('منشأ تصمیم', origins[d.origin] ?? ltr(d.origin ?? '—')),
      row('عامل محدودکننده', limiting[d.limiting_factor] ?? message(d.limiting_factor) ?? ltr(d.limiting_factor ?? '—')),
      d.distance_to_limit ? row('فاصله تا حد', ltr(d.distance_to_limit)) : null,
      row('آنچه تصمیم را تغییر می‌دهد', translateWhatChanges(d.what_changes_decision) ?? ltr(d.what_changes_decision ?? '—'))),
    h('details', { class: 'engine-reason' },
      h('summary', null, 'متن اصلی موتور'),
      h('p', { dir: 'ltr' }, a.reason)));
}

function alertsCard(a, ctx) {
  const l2 = a.L2 ?? {};
  const groups = [
    ['مانع سخت پوشش مدل', l2.envelope_vetoes, 'bad', 'هرگز قابل نادیده‌گرفتن نیست.'],
    ['گیت ریسک غربالگری', l2.screening_risk_gates, 'bad', a.override_1d_risk_gates_with_3d_solver ? 'با ادعای شما درباره حل‌گر سه‌بعدی نادیده گرفته شده است.' : 'تا رفع یا ادعای صریح مهار، پیشنهاد فاصله مسدود است.'],
    ['هشدار باز', a.open_advisories, 'warn', null],
    ['داده تأییدنشده', l2.unverified_inputs, 'neutral', null],
  ].filter(([, list]) => list?.length);
  const viab = l2.site_viability;
  return card('هشدارها و موانع', {
    tools: viab ? pill(viability[viab] ?? viab, validity[viab]?.[1] ?? 'neutral') : null,
  },
  groups.length
    ? groups.map(([title, list, tone, note]) => h('div', { class: `alert-group tone-${tone}` },
      h('h3', null, title, h('span', { class: 'count' }, fa(list.length))),
      note ? h('p', { class: 'muted' }, note) : null,
      h('ul', { class: 'msg-list' }, list.map(engineText))))
    : h('p', { class: 'muted' }, 'موتور هشدار، مانع یا داده تأییدنشده‌ای گزارش نکرده است. این به معنی تأیید سایت نیست.'),
  l2.unverified_inputs?.length ? h('button', { type: 'button', class: 'ghost', onclick: () => ctx.go('site') }, 'تکمیل داده‌های سایت') : null);
}

function listsCard(a) {
  const items = [
    ['review_m', 'نیازمند بازبینی یا تکمیل', 'warn'],
    ['deferred_m', 'موکول‌شده — نه ردشده', 'neutral'],
    ['outside_decision_goal_m', 'بیرون از سقف هدف — نه شکست در مدل', 'neutral'],
    ['excluded_by_land_m', 'خارج از سقف زمین', 'neutral'],
    ['excluded_by_min_well_separation_m', 'زیر حداقل جدایی فیزیکی چاه‌ها', 'bad'],
    ['reported_pass_outside_goal_m', 'پاس گزارش‌شده بیرون از هدف', 'neutral'],
  ].filter(([key]) => a[key]?.length);
  const ids = a.open_incomplete_layout_ids ?? [];
  return card('وضعیت گزینه‌ها', { sub: 'این فهرست‌ها رتبه یا امتیاز نیستند.' },
    items.length || ids.length || a.shortest_reported_pass_m != null
      ? h('dl', { class: 'chips-list' },
        a.shortest_reported_pass_m != null ? [h('dt', null, 'کوتاه‌ترین پاس قابل‌مقایسه'), h('dd', null, h('span', { class: 'chip', 'data-tone': 'ok', dir: 'ltr' }, m(a.shortest_reported_pass_m)))] : null,
        items.map(([key, label, tone]) => [h('dt', null, label),
          h('dd', null, a[key].map(value => h('span', { class: 'chip', 'data-tone': tone, dir: 'ltr' }, m(value))))]),
        ids.length ? [h('dt', null, 'چیدمان‌های با اجرای ناقص'), h('dd', null, ids.map(id => h('span', { class: 'chip', dir: 'ltr' }, id)))] : null)
      : h('p', { class: 'muted' }, 'هیچ گزینه‌ای کنار گذاشته، موکول یا نیازمند بازبینی نشده است.'));
}

function countsCard(a, ctx) {
  const e = a.evidence_summary ?? {};
  const tiles = [
    ['اجرای ثبت‌شده', e.runs_total_supplied],
    ['قابل‌مقایسه', e.runs_comparable],
    ['کنارگذاشته (نامقایسه‌پذیر)', e.runs_non_comparable, e.runs_non_comparable ? 'warn' : null],
    ['پاس کامل در محدوده', e.in_scope_passes, e.in_scope_passes ? 'ok' : null],
    ['  با مهر', e.in_scope_stamp_verified_passes],
    ['  بدون مهر (مشروط)', e.in_scope_conditional_unstamped_passes, e.in_scope_conditional_unstamped_passes ? 'warn' : null],
    ['رد حرارتی', e.in_scope_thermal_fails],
    ['رد هیدرولیکی', e.in_scope_hydraulic_fails],
  ];
  return card('شواهد به‌کاررفته', { tools: h('button', { type: 'button', class: 'ghost', onclick: () => ctx.go('runs') }, 'دفتر اجراها') },
    h('div', { class: 'tiles' }, tiles.map(([label, value, tone]) => h('div', { class: `tile${label.startsWith('  ') ? ' sub' : ''}`, 'data-tone': tone ?? null },
      h('span', null, label.trim()), h('strong', { dir: 'ltr' }, fa(value ?? 0))))));
}

function voiParamField(param) {
  return { temperatures_c: 'injection_c', kh_m_day_and_drawdown_limit_m: 'kh_m_day' }[param] ?? param;
}

export function voiList(a, ctx, limit = Infinity) {
  const list = (a.missing_input_voi ?? []).slice(0, limit);
  if (!list.length) return h('p', { class: 'muted' }, 'همه ورودی‌هایی که موتور برای ارزش اطلاعات بررسی می‌کند وارد شده‌اند.');
  const max = Math.max(1, ...list.map(item => item.relative_spacing_swing_pct ?? 0));
  return h('ol', { class: 'voi' }, list.map(item => h('li', null,
    h('div', { class: 'voi-head' },
      h('strong', null, fieldNames[item.parameter] ?? item.parameter),
      pill(voiStatus[item.status] ?? item.status, 'neutral'),
      item.can_trigger_blocking_gate ? pill('ممکن است مانع فعال کند', 'bad') : null,
      item.can_trigger_hydraulic_exceedance ? pill('ممکن است افت از حد بگذرد', 'warn') : null),
    h('div', { class: 'voi-bar', role: 'img', 'aria-label': `نوسان فاصله هدف ${num(item.relative_spacing_swing_pct ?? 0, 1)} درصد` },
      h('span', { style: `inline-size:${Math.max(2, (item.relative_spacing_swing_pct ?? 0) / max * 100)}%` })),
    h('p', { class: 'voi-meta' },
      item.sensitivity_computable
        ? ['نوسان فاصله هدف: ', ltr(`±${num(item.delta_target_spacing_m)} m (${num(item.relative_spacing_swing_pct, 1)}%)`), ' · تغییر η: ', ltr(num(item.delta_eta_proxy, 3))]
        : 'حساسیت عددی قابل محاسبه نبود.',
      item.potential_gate ? [' · ', message(item.potential_gate) ?? ltr(item.potential_gate)] : null),
    h('p', { class: 'voi-do' }, translateMeasurement(item.recommended_measurement) ?? ltr(item.recommended_measurement)),
    h('small', { class: 'raw-code', dir: 'ltr' }, item.plausible_range_tested),
    ctx.focusField ? h('button', { type: 'button', class: 'link', onclick: () => ctx.focusField(voiParamField(item.parameter)) }, 'وارد کردن این داده') : null)));
}

function leversCard(a) {
  const list = a.physical_levers ?? [];
  if (!list.length) return null;
  return card('اهرم‌های فیزیکی', { sub: 'گزینه‌هایی غیر از تغییر فاصله که موتور مطرح کرده است.' },
    h('ul', { class: 'msg-list' }, list.map(text => h('li', null, lever(text) ?? ltr(text)))));
}

export function renderDecision(root, ctx) {
  const { a } = ctx;
  if (!a) {
    root.append(h('div', { class: 'decision-empty' }, card(null, {}, empty('هنوز تحلیلی اجرا نشده',
      'داده‌های پایه سایت را وارد کنید و «اجرای تحلیل» را بزنید. موتور اولین آزمون، دلیل آن و داده‌های مؤثر بعدی را نشان می‌دهد.',
      h('button', { type: 'button', onclick: () => ctx.go('site') }, 'ورود داده‌های سایت'),
      h('button', { type: 'button', class: 'primary', onclick: ctx.analyze }, 'اجرای تحلیل')))));
    return;
  }
  root.append(staleNote(ctx.stale), hero(a, ctx),
    h('div', { class: 'cols' },
      h('div', { class: 'col' }, driverCard(a), listsCard(a), leversCard(a)),
      h('div', { class: 'col' }, alertsCard(a, ctx), countsCard(a, ctx),
        card('مؤثرترین داده بعدی', { sub: 'رتبه‌بندی ارزش اطلاعات موتور برای ورودی‌های نامعلوم یا پیش‌فرض.', tools: h('button', { type: 'button', class: 'ghost', onclick: () => ctx.go('site') }, 'همه موارد') },
          voiList(a, ctx, 3)))));
}

function runsAt(payload, row) {
  return (payload.runs ?? []).map((run, index) => ({ run, index })).filter(({ run }) => run.layout_id
    ? run.layout_id === row.layout_id
    : Math.abs(run.distance_m - row.distance_m) < 1e-6 && (run.corridor_id ?? row.corridor_id) === row.corridor_id);
}

function selectionView(a, payload, row, ctx) {
  if (!row) return h('p', { class: 'muted' }, 'یک نقطه روی نقشه یا یک ردیف جدول را انتخاب کنید.');
  const [evLabel, evKind] = evidence(row.run_evidence);
  const slot = slotFor(a, row);
  const runs = runsAt(payload, row);
  return h('div', { class: 'selection-body' },
    h('div', { class: 'selection-head' },
      h('strong', { dir: 'ltr' }, m(row.distance_m)),
      ltr(row.layout_id, 'muted ltr'),
      row.corridor_id !== 'default' ? pill(`کریدور ${row.corridor_id}`, 'neutral', { dir: 'auto' }) : null,
      pill(evLabel, { pass: 'ok', fail: 'bad', conflict: 'bad', invalid: 'warn', partial: 'warn' }[evKind] ?? 'neutral'),
      slot ? pill(`آزمون پیشنهادی ${fa(slot.slot)}`, 'info') : null),
    h('dl', { class: 'facts compact' },
      h('dt', null, 'رده فاصله (قاعده هندسی)'), h('dd', null, spacing[row.spacing_status]?.[0] ?? row.spacing_status),
      h('dt', null, 'L/R حرارتی'), h('dd', { dir: 'ltr' }, `${num(row.ratio_full)}${row.ratio_screen_only != null ? ` · screen ${num(row.ratio_screen_only)}` : ''}`),
      h('dt', null, 'نسبت به کف سیاست'), h('dd', { dir: 'ltr' }, `${row.pipe_delta_vs_floor_m >= 0 ? '+' : ''}${num(row.pipe_delta_vs_floor_m)} m`),
      row.within_land_max != null ? [h('dt', null, 'سقف زمین'), h('dd', null, row.within_land_max ? 'داخل سقف' : 'خارج از سقف')] : null,
      h('dt', null, 'برچسب‌ها'), h('dd', null, row.labels.map(label => stageLabels[label] ?? label).join('، '))),
    runs.length
      ? h('ul', { class: 'run-mini' }, runs.map(({ run, index }) => h('li', null,
        h('span', null, `اجرای ${fa(index + 1)}: `),
        `${quality[run.quality ?? 'unknown']?.[0]} · حرارتی ${outcome[run.thermal ?? 'unknown']?.[0]} · هیدرولیکی ${outcome[run.hydraulic ?? 'unknown']?.[0]}`,
        run.note ? h('em', null, ` — ${run.note}`) : null)))
      : h('p', { class: 'muted' }, 'برای این گزینه نتیجه‌ای از مدل بیرونی ثبت نشده است.'),
    h('button', { type: 'button', onclick: () => ctx.prefill({ distance_m: row.distance_m, layout_id: row.layout_id, corridor_id: row.corridor_id }) }, 'ثبت نتیجه برای این گزینه'));
}

export function renderCompare(ctx) {
  const { a, payload } = ctx;
  const legend = document.getElementById('legend');
  legend.replaceChildren(...LEGEND.map(([kind, label]) => h('span', { class: 'legend-item' }, legendIcon(kind), label)),
    h('span', { class: 'legend-item' }, h('i', { class: 'sw band' }), 'بین کف و هدف سیاست'),
    h('span', { class: 'legend-item' }, h('i', { class: 'sw win' }), 'پنجره پیشنهادی'));
  const map = document.getElementById('map');
  const proxies = document.getElementById('proxy-charts');
  const body = document.getElementById('stage3');
  const selection = document.getElementById('selection');
  map.replaceChildren();
  proxies.replaceChildren();
  body.replaceChildren();
  selection.replaceChildren();
  if (!a) {
    map.append(empty('نقشه‌ای برای نمایش نیست', 'پس از اجرای تحلیل، گزینه‌ها، اجراها و مرزهای سیاست اینجا نمایش داده می‌شوند.'));
    return;
  }
  if (ctx.stale) map.append(staleNote(true));
  const opts = { selected: ctx.selected, onSelect: ctx.select };
  const svg = distanceMap(a, payload, opts);
  if (svg) map.append(svg);
  const charts = proxyCharts(a, payload, opts);
  proxies.append(...(charts.length ? charts : [h('p', { class: 'muted', dir: 'rtl' }, 'موتور برای این سناریو شاخص غربالگری قابل نمایشی برنگردانده است.')]));
  const rows = a.stage3 ?? [];
  for (const row of rows) {
    const [evLabel, evKind] = evidence(row.run_evidence);
    const [spLabel, spTone] = spacing[row.spacing_status] ?? [row.spacing_status, 'neutral'];
    const slot = slotFor(a, row);
    const isPass = a.shortest_reported_pass_layout_id === row.layout_id;
    const tr = h('tr', { tabindex: 0, 'aria-selected': String(row.layout_id === ctx.selected), 'data-key': row.layout_id },
      h('th', { scope: 'row' }, ltr(row.layout_id), row.corridor_id !== 'default' ? h('small', { class: 'muted ltr', dir: 'ltr' }, ` ${row.corridor_id}`) : null),
      h('td', { dir: 'ltr', class: 'num' }, num(row.distance_m)),
      h('td', { dir: 'ltr', class: 'num' }, num(row.ratio_full), row.ratio_screen_only != null ? h('small', null, ` / ${num(row.ratio_screen_only)}`) : null),
      h('td', null, pill(spLabel, spTone), row.within_land_max === false ? pill('خارج از زمین', 'neutral') : null,
        Number.isFinite(payload.decision_max_m) && row.distance_m > payload.decision_max_m ? pill('بیرون از هدف', 'neutral') : null),
      h('td', { dir: 'ltr', class: 'num' }, row.eta_proxy_full == null ? '—' : `${num(row.eta_proxy_full)} (${num(row.heuristic_band_full?.[0])}–${num(row.heuristic_band_full?.[1])})`),
      h('td', { dir: 'ltr', class: 'num' }, row.thiem_drawdown_est_m == null ? '—' : `${num(row.thiem_drawdown_est_m)} m (×${num(row.thiem_drawdown_ratio)})`),
      h('td', null, pill(evLabel, { pass: 'ok', fail: 'bad', conflict: 'bad', invalid: 'warn', partial: 'warn' }[evKind] ?? 'neutral')),
      h('td', { dir: 'ltr', class: 'num' }, row.metric_value == null ? '—' : `${num(row.metric_value)} (${row.signed_margin >= 0 ? '+' : ''}${num(row.signed_margin, 3)})`),
      h('td', { dir: 'ltr', class: 'num' }, row.drawdown_m == null ? '—' : `${num(row.drawdown_m)} m (${row.hydraulic_margin >= 0 ? '+' : ''}${num(row.hydraulic_margin, 3)})`),
      h('td', null,
        slot ? pill(`پیشنهاد ${fa(slot.slot)}`, 'info') : null,
        isPass ? pill('کوتاه‌ترین پاس', 'ok') : null,
        h('span', { class: 'muted' }, row.labels.map(label => stageLabels[label] ?? label).join('، '))));
    tr.addEventListener('click', () => ctx.select(row.layout_id));
    tr.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        ctx.select(row.layout_id);
      }
    });
    body.append(tr);
  }
  if (!rows.length) body.append(h('tr', null, h('td', { colspan: 10 }, 'موتور گزینه‌ای برای مقایسه برنگردانده است.')));
  selection.append(selectionView(a, payload, rows.find(row => row.layout_id === ctx.selected), ctx));
}

const fpRows = [
  ['physics_fingerprint', 'فیزیک سامانه و مدل', 'baseline_physics_fingerprint'],
  ['criteria_fingerprint', 'متن معیار و ابعاد فعال', 'baseline_criteria_fingerprint'],
  ['threshold_fingerprint', 'آستانه‌های عددی', null],
  ['policy_fingerprint', 'معیار + آستانه', null],
  ['context_fingerprint', 'شرایط کامل مقایسه', 'baseline_context_fingerprint'],
];

export function renderEvidence(root, ctx) {
  const { a } = ctx;
  if (!a) {
    root.append(card(null, {}, empty('شواهدی برای ارزیابی نیست', 'پس از اجرای تحلیل، تفکیک ادعای مدل از شواهد تأییدشده اینجا نمایش داده می‌شود.')));
    return;
  }
  const ledger = a.epistemic_ledger ?? {};
  const mc = ledger.model_claims ?? {};
  const ve = ledger.verified_evidence ?? {};
  const ce = ledger.conditional_unstamped_evidence ?? {};
  const c = a.comparability ?? {};
  const facts = list => h('dl', { class: 'facts compact' }, list.map(([label, value]) => [h('dt', null, label), h('dd', { dir: 'auto' }, value)]));
  const assertion = text => ({
    assume_local_thermal_order: 'فرض روند حرارتی محلی',
    override_1d_risk_gates_with_3d_solver: 'ادعای مهار ریسک یک‌بعدی در حل‌گر سه‌بعدی',
  })[text] ?? (/^series_id_comparability_assumed_on_(\d+)_unstamped_runs$/.test(text)
    ? `مقایسه‌پذیری ${fa(text.match(/\d+/)[0])} اجرای بدون مهر فقط با شناسه سری فرض شده`
    : text);
  root.append(staleNote(ctx.stale),
    h('div', { class: 'ledger' },
      card('ادعای مدل', { sub: 'محاسبه تحلیلی موتور؛ نه نتیجه حل‌گر.', class: 'card ledger-card', 'data-tone': 'neutral' }, facts([
        ['η پروکسی در فاصله هدف', ltr(num(mc.eta_proxy_full_at_target))],
        ['کف سیاست', ltr(m(mc.policy_floor_m))],
        ['هدف سیاست', ltr(m(mc.policy_target_m))],
        ['افت Thiem در هدف', ltr(m(mc.thiem_drawdown_est_at_target_m))],
        ['مؤثرترین داده نامعلوم', fieldNames[mc.top_missing_input_voi] ?? mc.top_missing_input_voi ?? '—'],
      ])),
      card('شواهد تأییدشده', { sub: 'اجراهای بررسی‌شده با مهر اثرانگشت.', class: 'card ledger-card', 'data-tone': 'ok' }, facts([
        ['چیدمان بررسی‌شده با مهر', fa(ve.stamp_verified_checked_layouts ?? 0)],
        ['پاس با مهر در محدوده', fa(ve.stamp_verified_in_scope_passes ?? 0)],
        ['کوتاه‌ترین پاس تأییدشده', ltr(m(ve.shortest_verified_pass_m))],
        ['چیدمان فقط با اجرای نامعتبر', fa(ve.invalid_non_convergent_layouts ?? 0)],
        ['چیدمان حل‌نشده', fa(ve.unresolved_layouts ?? 0)],
      ])),
      card('شواهد مشروط', { sub: 'اجرای بدون مهر؛ فقط با شناسه سری تطبیق داده شده.', class: 'card ledger-card', 'data-tone': 'warn' }, facts([
        ['چیدمان بررسی‌شده بدون مهر', fa(ce.unstamped_checked_layouts ?? 0)],
        ['پاس بدون مهر در محدوده', fa(ce.unstamped_in_scope_passes ?? 0)],
        ['کوتاه‌ترین پاس مشروط', ltr(m(ce.shortest_conditional_unstamped_pass_m))],
      ])),
      card('فرض‌های کاربر', { sub: 'ادعاهایی که موتور تأیید نمی‌کند.', class: 'card ledger-card', 'data-tone': 'info' },
        (ledger.user_assertions ?? []).length
          ? h('ul', { class: 'msg-list' }, ledger.user_assertions.map(text => h('li', null, assertion(text))))
          : h('p', { class: 'muted' }, 'فرض اعلام‌شده‌ای وجود ندارد.'))),
    h('div', { class: 'cols' },
      h('div', { class: 'col' },
        card('اثرانگشت شرایط', { sub: 'مبنای پروژه با «مهر شرایط فعلی» ثبت می‌شود؛ تغییر بعدی ورودی‌ها اجراهای بدون مهر فردی را قرنطینه می‌کند.' },
          h('div', { class: 'table-wrap' }, h('table', { class: 'data-table fp' },
            h('thead', null, h('tr', null, h('th', null, 'بخش'), h('th', null, 'فعلی'), h('th', null, 'مبنای پروژه'), h('th', null, 'وضعیت'))),
            h('tbody', null, fpRows.map(([key, label, baseKey]) => {
              const base = baseKey ? c[baseKey] : undefined;
              const state = baseKey == null ? '—' : base == null ? pill('ثبت نشده', 'neutral') : base === c[key] ? pill('برابر', 'ok') : pill('تغییر کرده', 'warn');
              return h('tr', null, h('th', { scope: 'row' }, label), h('td', null, code(c[key] ?? '—')), h('td', null, baseKey ? code(base ?? '—') : '—'), h('td', null, state));
            }))))),
        card('آستانه و هویت سری', {}, facts([
          ['شناسه سری', ltr(c.series_id ?? '—')],
          ['نسخه مدل', ltr(c.model_version ?? '—')],
          ['افق', c.horizon_years != null ? ltr(`${num(c.horizon_years)} yr`) : '—'],
          ['شاخص کمّی', c.metric_spec ? ltr(`${c.metric_spec.name} ${c.metric_spec.pass_if === 'lte' ? '≤' : '≥'} ${num(c.metric_spec.limit)} ${c.metric_spec.unit}`) : 'تعریف نشده'],
          ['اجرای ارزیابی‌شده مجدد از داده خام', fa(c.rethresholded_runs_count ?? 0)],
        ]))),
      h('div', { class: 'col' },
        card('اجراهای کنارگذاشته', { sub: 'این اجراها حذف نشده‌اند؛ فقط در تصمیم فعلی به کار نمی‌روند.' },
          (c.non_comparable_runs ?? []).length
            ? h('ul', { class: 'nc-list' }, c.non_comparable_runs.map(item => h('li', null,
              h('div', { class: 'nc-head' }, h('strong', null, `اجرای ${fa(item.run_index + 1)}`), ltr(m(item.distance_m)),
                item.can_reevaluate_from_raw ? pill('قابل ارزیابی مجدد از داده خام', 'info') : null),
              h('ul', { class: 'msg-list' }, item.reasons.map(engineText)))))
            : h('p', { class: 'muted' }, 'همه اجراهای ثبت‌شده با شرایط فعلی قابل‌مقایسه‌اند.')),
        card('عملیات مقایسه‌پذیری موتور', {},
          h('div', { class: 'op' },
            h('div', null, h('strong', null, 'مهر شرایط فعلی'), h('p', { class: 'muted' }, `اثرانگشت فعلی را روی اجراهای قابل‌مقایسه بدون مهر می‌نشاند و مبنای پروژه را ثبت می‌کند. اکنون ${fa(c.unstamped_runs_count ?? 0)} اجرای بدون مهر.`)),
            h('button', {
              type: 'button', onclick: ctx.stamp,
              disabled: !(ctx.project.runs?.length) || ((c.unstamped_runs_count ?? 0) === 0 && c.baseline_context_fingerprint === c.context_fingerprint),
            }, 'مهر شرایط فعلی')),
          h('div', { class: 'op' },
            h('div', null, h('strong', null, 'ارزیابی مجدد از داده خام و مهر'), h('p', { class: 'muted' }, `اجراهایی را که فیزیک و متن معیارشان یکسان و فقط آستانه‌شان عوض شده، از مقدار خام دوباره داوری و مهر می‌کند. نامزد فعلی: ${fa((c.rethresholdable_quarantined_count ?? 0) + (c.rethresholded_runs_count ?? 0))}.`)),
            h('button', {
              type: 'button', onclick: ctx.rethreshold,
              disabled: !(ctx.project.runs?.length) || ((c.rethresholdable_quarantined_count ?? 0) + (c.rethresholded_runs_count ?? 0)) === 0,
            }, 'ارزیابی مجدد و مهر'))))));
}

export function renderSiteInsight(readout, insight, ctx) {
  const { a } = ctx;
  if (!a) {
    readout.append(h('div', { class: 'readout-empty' }, 'پس از اجرای تحلیل، کمیت‌های فیزیکی محاسبه‌شده موتور اینجا نمایش داده می‌شوند.'));
    return;
  }
  const l0 = a.L0 ?? {};
  const l2 = a.L2 ?? {};
  const l1 = a.L1_at_target;
  const sats = l0.satellites ?? {};
  const thiem = sats.hydraulic_thiem;
  const tile = (label, value, unit, note) => h('div', { class: 'metric' }, h('span', null, label),
    h('strong', { dir: 'ltr' }, value, unit ? h('small', null, ` ${unit}`) : null), note ? h('em', null, note) : null);
  const [hsLabel, hsTone] = hydraulicStatus[a.hydraulic_feasibility] ?? [a.hydraulic_feasibility, 'neutral'];
  readout.append(staleNote(ctx.stale),
    h('div', { class: 'metrics' },
      tile('شعاع حرارتی R_th', num(l0.radius_full_m), 'm', l0.radius_screen_only_m != null ? `فقط اسکرین: ${num(l0.radius_screen_only_m)} m` : null),
      tile('کف / هدف سیاست', `${num(l2.policy_floor_m, 1)} / ${num(l2.policy_target_m, 1)}`, 'm', `آزمون بازتر: ${num(l2.policy_wider_m, 1)} m`),
      tile('η پروکسی در هدف', l1 ? num(l1.eta_proxy_full) : '—', null, l1 ? `بازه heuristic ${num(l1.heuristic_band_full?.[0])}–${num(l1.heuristic_band_full?.[1])}` : 'محاسبه نشد'),
      tile('عدد رسانش N', num(l0.n_conduction_full, 3), null, `طول پخش ${num(l0.l_diff_m)} m`),
      tile('اختلاف دما ΔT', l0.contrast_k != null ? num(l0.contrast_k) : '—', 'K', l0.b_buoy != null ? `شناوری B = ${num(l0.b_buoy)}` : 'شناوری نامعلوم'),
      tile('دبی اوج مؤثر', num(l0.effective_peak_flow_m3_s, 5), 'm³/s', l0.effective_peak_flow_assumed ? 'برآورد موتور' : 'از ورودی شما'),
      tile('حجم فصلی', num(l0.volume_m3), 'm³', null),
      tile('حداقل جدایی فیزیکی چاه', num(a.min_physical_well_separation_m), 'm', null)),
    h('div', { class: 'sat-row' },
      h('div', { class: 'sat' }, h('span', null, 'جریان زمینه'),
        sats.ambient_drift?.active ? h('strong', { dir: 'ltr' }, `D_f ${num(sats.ambient_drift.drift_ratio_full, 3)}${sats.ambient_drift.axial_drift_ratio_full != null ? ` · axial ${num(sats.ambient_drift.axial_drift_ratio_full, 3)}` : ''}`) : pill('غیرفعال — داده نیست', 'neutral')),
      h('div', { class: 'sat' }, h('span', null, 'تعادل فصلی'),
        sats.energy_balance?.active ? h('strong', { dir: 'ltr' }, `imbalance ${num(sats.energy_balance.imbalance, 3)}`) : pill('غیرفعال — داده نیست', 'neutral')),
      h('div', { class: 'sat' }, h('span', null, 'پیش‌بررسی Thiem'),
        thiem ? [pill(hsLabel, hsTone), h('strong', { dir: 'ltr' }, `${num(thiem.estimated_drawdown_m)} / ${num(thiem.drawdown_limit_m)} m @ ${num(thiem.evaluated_at_distance_m, 1)} m`)] : pill('غیرفعال — Kh و حد افت لازم است', 'neutral')),
      h('div', { class: 'sat' }, h('span', null, 'وضعیت سایت'), pill(viability[l2.site_viability] ?? l2.site_viability, validity[l2.site_viability]?.[1] ?? 'neutral'))));
  const assumptions = [...(l2.assumptions ?? []), ...(l1?.conditional_assumptions ?? [])];
  insight.append(
    card('کدام داده را اول تکمیل کنم؟', { sub: 'ارزش اطلاعات: اگر این ورودی در بازه محتمل تغییر کند، فاصله هدف چقدر جابه‌جا می‌شود.', class: 'card span-2' }, voiList(a, ctx)),
    card('فرض‌های فعال موتور', { sub: 'موتور در نبود داده، این مقادیر را به کار برده است.' },
      assumptions.length ? h('ul', { class: 'msg-list' }, assumptions.map(engineText)) : h('p', { class: 'muted' }, 'فرض پیش‌فرضی به کار نرفته است.')),
    leversCard(a));
}

export function renderTechnical(root, ctx) {
  const { a, payload } = ctx;
  root.append(
    card('موتور', {}, h('dl', { class: 'facts compact' },
      h('dt', null, 'فایل'), h('dd', null, code(ctx.engine?.file ?? '—')),
      h('dt', null, 'شناسه'), h('dd', { dir: 'ltr' }, ctx.engine?.title ?? '—'),
      a ? [h('dt', null, 'نسخه خروجی'), h('dd', null, code(a.version))] : null,
      a ? [h('dt', null, 'کد اقدام'), h('dd', null, code(a.action))] : null,
      a ? [h('dt', null, 'حالت جست‌وجو'), h('dd', null, code(a.search_mode))] : null,
      a ? [h('dt', null, 'گام معنادار به‌کاررفته'), h('dd', { dir: 'ltr' }, `${num(a.meaningful_step_m)} m`)] : null)),
    a?.stage2_assumptions?.length ? card('فرض‌های مرحله جست‌وجو', {}, h('ul', { class: 'msg-list' }, a.stage2_assumptions.map(engineText))) : null,
    a ? card('محدودیت‌های اعلام‌شده موتور', {}, h('p', { dir: 'ltr', class: 'limitations' }, a.limitations)) : null,
    card('ورودی ارسال‌شده به advise()', { class: 'card span-2', tools: h('button', { type: 'button', class: 'ghost', onclick: ctx.exportProject }, 'ذخیره فایل پروژه') },
      h('pre', { id: 'raw-input', dir: 'ltr', tabindex: 0 }, payload ? JSON.stringify(payload, null, 2) : '—')),
    card('خروجی خام موتور', { class: 'card span-2', tools: h('button', { type: 'button', class: 'ghost', onclick: ctx.exportAnalysis, disabled: !a || ctx.stale }, 'ذخیره خروجی تحلیل') },
      ctx.stale ? staleNote(true) : null,
      h('pre', { id: 'raw', dir: 'ltr', tabindex: 0 }, a ? JSON.stringify(a, null, 2) : 'هنوز تحلیلی اجرا نشده است.')));
}
