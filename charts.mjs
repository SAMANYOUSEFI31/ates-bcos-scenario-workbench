import { s } from './ui.mjs';
import { evidence, num, roles, spacing } from './vocab.mjs';

const W = 1000;
const ML = 44;
const MR = 30;

function niceStep(span, count) {
  const raw = span / Math.max(1, count);
  const power = 10 ** Math.floor(Math.log10(raw));
  const unit = raw / power;
  return (unit >= 5 ? 5 : unit >= 2 ? 2 : 1) * power;
}

export function references(a, payload) {
  const l2 = a.L2 ?? {};
  return [
    [l2.policy_floor_m, 'کف سیاست', 'policy'],
    [l2.policy_target_m, 'هدف سیاست', 'policy'],
    [l2.policy_wider_m, 'آزمون بازتر', 'policy-wide'],
    [payload.land_max_m, 'سقف زمین', 'land'],
    [payload.decision_max_m, 'سقف هدف پروژه', 'goal'],
  ].filter(([value]) => Number.isFinite(value));
}

export function xScale(a, payload) {
  const values = [
    ...(a.stage3 ?? []).map(row => row.distance_m),
    ...(a.batch_plan ?? []).map(slot => slot.distance_m),
    ...references(a, payload).map(([value]) => value),
    ...(a.recommended_window_m ?? []),
    ...(a.tested_thermal_transition_m ?? []),
  ].filter(Number.isFinite);
  if (!values.length) return null;
  let lo = Math.min(...values);
  let hi = Math.max(...values);
  const pad = (hi - lo) * 0.07 || Math.max(1, hi * 0.1);
  lo = Math.max(0, lo - pad);
  hi += pad;
  const step = niceStep(hi - lo, 6);
  const ticks = [];
  for (let t = Math.ceil(lo / step) * step; t <= hi + 1e-9; t += step) ticks.push(Number(t.toPrecision(12)));
  const x = value => ML + (value - lo) / (hi - lo) * (W - ML - MR);
  return { x, lo, hi, ticks };
}

function marker(kind, cx, cy, r = 9) {
  const g = s('g', { class: `mk mk-${kind}` });
  if (kind === 'pass') {
    g.append(s('circle', { cx, cy, r }), s('path', { d: `M${cx - 4.5} ${cy}l3.2 3.4l6-7`, class: 'mk-glyph' }));
  } else if (kind === 'fail') {
    g.append(s('circle', { cx, cy, r }), s('path', { d: `M${cx - 4} ${cy - 4}l8 8M${cx + 4} ${cy - 4}l-8 8`, class: 'mk-glyph' }));
  } else if (kind === 'partial') {
    g.append(s('circle', { cx, cy, r }), s('path', { d: `M${cx} ${cy - r}a${r} ${r} 0 0 1 0 ${2 * r}z`, class: 'mk-half' }));
  } else if (kind === 'invalid') {
    g.append(s('circle', { cx, cy, r }), s('path', { d: `M${cx - 5} ${cy + 5}l10 -10`, class: 'mk-glyph' }));
  } else if (kind === 'conflict') {
    g.append(s('path', { d: `M${cx} ${cy - r - 1}l${r + 1} ${2 * r}h${-2 * r - 2}z` }), s('text', { x: cx, y: cy + 6, class: 'mk-text' }, '!'));
  } else {
    g.append(s('circle', { cx, cy, r }));
  }
  return g;
}

export const LEGEND = [
  ['untested', 'آزموده‌نشده'],
  ['pass', 'پاس کامل'],
  ['fail', 'رد (حرارتی یا هیدرولیکی)'],
  ['partial', 'ناقص یا حل‌نشده'],
  ['invalid', 'اجرای نامعتبر'],
  ['conflict', 'تعارض نتایج'],
  ['slot', 'آزمون پیشنهادی موتور'],
];

export function legendIcon(kind) {
  const svg = s('svg', { viewBox: '0 0 24 24', width: 18, height: 18, 'aria-hidden': 'true' });
  if (kind === 'slot') svg.append(s('rect', { x: 5, y: 5, width: 14, height: 14, transform: 'rotate(45 12 12)', class: 'slot-ring' }));
  else svg.append(marker(kind, 12, 12, 7));
  return svg;
}

export function rowKey(row) {
  return row.layout_id;
}

export function slotFor(a, row) {
  return (a.batch_plan ?? []).find(slot => (slot.layout_id ? slot.layout_id === row.layout_id
    : Math.abs(slot.distance_m - row.distance_m) < 1e-6 && (slot.corridor_id ?? 'default') === row.corridor_id));
}

export function distanceMap(a, payload, { selected, onSelect }) {
  const scale = xScale(a, payload);
  if (!scale) return null;
  const { x, ticks } = scale;
  const rows = a.stage3 ?? [];
  const slots = a.batch_plan ?? [];
  const corridors = [...new Set([...rows.map(row => row.corridor_id), ...slots.map(slot => slot.corridor_id ?? 'default')])]
    .sort((p, q) => (p === 'default' ? -1 : q === 'default' ? 1 : p.localeCompare(q)));
  const laneH = 64;
  const top = 64;
  const lanesBottom = top + corridors.length * laneH;
  const bracket = a.tested_thermal_transition_m;
  const axisY = lanesBottom + (bracket ? 44 : 18);
  const height = axisY + 34;
  const svg = s('svg', {
    viewBox: `0 0 ${W} ${height}`, class: 'map', role: 'group',
    'aria-label': 'نقشه گزینه‌ها بر حسب فاصله؛ فاصله کمتر در سمت چپ',
  });
  const laneY = corridor => top + corridors.indexOf(corridor ?? 'default') * laneH;

  corridors.forEach((corridor, index) => {
    svg.append(s('rect', { x: ML, y: laneY(corridor), width: W - ML - MR, height: laneH, class: index % 2 ? 'lane alt' : 'lane' }));
    if (corridors.length > 1 || corridor !== 'default') {
      svg.append(s('text', { x: ML + 6, y: laneY(corridor) + 14, class: 'lane-label' }, `corridor ${corridor}`));
    }
  });

  const l2 = a.L2 ?? {};
  if (Number.isFinite(l2.policy_floor_m) && Number.isFinite(l2.policy_target_m)) {
    svg.append(s('rect', { x: x(l2.policy_floor_m), y: top, width: x(l2.policy_target_m) - x(l2.policy_floor_m), height: lanesBottom - top, class: 'band' }));
  }
  const window = a.recommended_window_m;
  if (window?.length === 2) {
    const wx = x(window[0]);
    const ww = Math.max(3, x(window[1]) - wx);
    svg.append(s('rect', { x: wx, y: top - 4, width: ww, height: lanesBottom - top + 8, class: 'win', rx: 4 }));
  }

  const placed = [];
  references(a, payload).sort((p, q) => p[0] - q[0]).forEach(([value, label, cls]) => {
    const px = x(value);
    const row = placed.filter(item => Math.abs(item - px) < 128).length % 2;
    placed.push(px);
    svg.append(s('line', { x1: px, x2: px, y1: row ? 40 : 22, y2: lanesBottom, class: `ref ${cls}` }));
    svg.append(s('text', { x: px, y: row ? 36 : 18, class: `ref-label ${cls}` }, `${label} ${num(value, 1)}`));
  });

  if (bracket?.length === 2) {
    const y = lanesBottom + 14;
    const x1 = x(bracket[0]);
    const x2 = x(bracket[1]);
    svg.append(s('path', { d: `M${x1} ${y - 6}v6H${x2}v-6`, class: 'bracket' }));
    svg.append(s('text', { x: (x1 + x2) / 2, y: y + 16, class: 'bracket-label' }, 'بازه بین دو نتیجه آزموده‌شده — داخل آن نامعلوم'));
  }

  svg.append(s('line', { x1: ML, x2: W - MR, y1: axisY, y2: axisY, class: 'axis' }));
  for (const tick of ticks) {
    svg.append(s('line', { x1: x(tick), x2: x(tick), y1: axisY, y2: axisY + 5, class: 'axis' }));
    svg.append(s('text', { x: x(tick), y: axisY + 19, class: 'tick' }, `${num(tick, 1)} m`));
  }

  const seen = new Map();
  rows.forEach(row => {
    const [label, kind] = evidence(row.run_evidence);
    const laneTop = laneY(row.corridor_id);
    const sameSpot = `${row.corridor_id}|${row.distance_m}`;
    const offset = seen.get(sameSpot) ?? 0;
    seen.set(sameSpot, offset + 1);
    const cx = x(row.distance_m);
    const cy = laneTop + laneH / 2 - 4 + offset * 12;
    const slot = slotFor(a, row);
    const outsideLand = row.within_land_max === false;
    const outsideGoal = Number.isFinite(payload.decision_max_m) && row.distance_m > payload.decision_max_m + 1e-9;
    const name = `${num(row.distance_m)} متر، ${row.layout_id}${row.corridor_id !== 'default' ? `، کریدور ${row.corridor_id}` : ''}؛ ${label}؛ ${spacing[row.spacing_status]?.[0] ?? row.spacing_status}${slot ? `؛ آزمون پیشنهادی ${slot.slot}: ${roles[slot.role] ?? slot.role}` : ''}${outsideLand ? '؛ خارج از سقف زمین' : ''}${outsideGoal ? '؛ بیرون از سقف هدف' : ''}`;
    const g = s('g', {
      class: `point${rowKey(row) === selected ? ' selected' : ''}`, tabindex: 0, role: 'button',
      'aria-label': name, 'aria-pressed': String(rowKey(row) === selected), 'data-key': rowKey(row),
    });
    g.append(s('title', null, name));
    if (slot) {
      g.append(s('rect', { x: cx - 15, y: cy - 15, width: 30, height: 30, transform: `rotate(45 ${cx} ${cy})`, class: 'slot-ring' }));
      g.append(s('circle', { cx: cx + 15, cy: cy - 17, r: 8, class: 'slot-badge' }), s('text', { x: cx + 15, y: cy - 13.5, class: 'slot-num' }, String(slot.slot)));
    }
    g.append(marker(kind, cx, cy));
    const flags = `${outsideLand ? '×زمین ' : ''}${outsideGoal ? '!هدف' : ''}`.trim();
    g.append(s('text', { x: cx, y: cy + 24, class: 'pt-label' }, num(row.distance_m, 1)));
    if (flags) g.append(s('text', { x: cx, y: cy + 35, class: 'pt-flag' }, flags));
    g.addEventListener('click', () => onSelect(rowKey(row)));
    g.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        onSelect(rowKey(row));
      }
    });
    svg.append(g);
  });

  for (const slot of slots) {
    if (rows.some(row => slotFor(a, row) === slot)) continue;
    const cx = x(slot.distance_m);
    const cy = laneY(slot.corridor_id) + laneH / 2 - 4;
    svg.append(s('rect', { x: cx - 13, y: cy - 13, width: 26, height: 26, transform: `rotate(45 ${cx} ${cy})`, class: 'slot-ring solo' }));
    svg.append(s('text', { x: cx, y: cy + 4, class: 'slot-num dark' }, String(slot.slot)));
    svg.append(s('text', { x: cx, y: cy + 26, class: 'pt-label' }, num(slot.distance_m, 1)));
  }
  return svg;
}

function miniChart(scale, { title, note, points, ref, yMax, unit, selected, onSelect }) {
  const height = 168;
  const top = 34;
  const bottom = height - 26;
  const values = points.flatMap(point => [point.y, point.lo, point.hi]).concat(ref ? [ref.y] : []).filter(Number.isFinite);
  const lo = Math.min(0, ...values);
  const hi = yMax ?? Math.max(...values, 1e-9) * 1.18;
  const y = value => bottom - (value - lo) / (hi - lo || 1) * (bottom - top);
  const svg = s('svg', { viewBox: `0 0 ${W} ${height}`, class: 'mini', role: 'img', 'aria-label': `${title}. ${note}` });
  svg.append(s('text', { x: W - MR, y: 16, class: 'mini-title' }, title));
  svg.append(s('text', { x: W - MR, y: 30, class: 'mini-note' }, note));
  const step = niceStep(hi - lo, 3);
  for (let t = Math.ceil(lo / step) * step; t <= hi + 1e-9; t += step) {
    svg.append(s('line', { x1: ML, x2: W - MR, y1: y(t), y2: y(t), class: 'grid' }));
    svg.append(s('text', { x: ML - 6, y: y(t) + 4, class: 'ytick' }, num(t, 2)));
  }
  svg.append(s('text', { x: ML - 6, y: top - 10, class: 'ytick' }, unit));
  if (ref && Number.isFinite(ref.y)) {
    svg.append(s('line', { x1: ML, x2: W - MR, y1: y(ref.y), y2: y(ref.y), class: 'limit-line' }));
    svg.append(s('text', { x: ML + 6, y: y(ref.y) - 5, class: 'limit-label' }, ref.label));
  }
  for (const point of points) {
    const px = scale.x(point.x);
    const g = s('g', { class: `mini-pt tone-${point.tone ?? 'neutral'}${point.key === selected ? ' selected' : ''}` });
    g.append(s('title', null, point.label));
    if (Number.isFinite(point.lo) && Number.isFinite(point.hi)) {
      g.append(s('path', { d: `M${px} ${y(point.lo)}V${y(point.hi)}M${px - 5} ${y(point.lo)}h10M${px - 5} ${y(point.hi)}h10`, class: 'whisker' }));
    }
    g.append(s('circle', { cx: px, cy: y(point.y), r: point.hollow ? 4.5 : 5.5, class: point.hollow ? 'hollow' : '' }));
    g.addEventListener('click', () => onSelect(point.key));
    svg.append(g);
  }
  return svg;
}

export function proxyCharts(a, payload, opts) {
  const scale = xScale(a, payload);
  if (!scale) return [];
  const rows = a.stage3 ?? [];
  const charts = [];
  const etaRows = rows.filter(row => Number.isFinite(row.eta_proxy_full));
  if (etaRows.length) {
    const points = etaRows.flatMap(row => {
      const list = [{
        key: row.layout_id, x: row.distance_m, y: row.eta_proxy_full, lo: row.heuristic_band_full?.[0], hi: row.heuristic_band_full?.[1],
        label: `${num(row.distance_m)} m: η=${num(row.eta_proxy_full)} (${num(row.heuristic_band_full?.[0])}–${num(row.heuristic_band_full?.[1])})`,
      }];
      if (Number.isFinite(row.eta_proxy_screen_only)) {
        list.push({ key: row.layout_id, x: row.distance_m + 0.0001, y: row.eta_proxy_screen_only, hollow: true, label: `${num(row.distance_m)} m: η فقط اسکرین=${num(row.eta_proxy_screen_only)}` });
      }
      return list;
    });
    charts.push(miniChart(scale, {
      ...opts, points, yMax: 1, unit: 'η',
      title: 'پروکسی بازیافت حرارتی η با بازه heuristic',
      note: 'کالیبره‌نشده، برای محیط متخلخل همگن؛ پیش‌بینی حل‌گر نیست. دایره توخالی: هندسه فقط اسکرین.',
    }));
  }
  const thiemRows = rows.filter(row => Number.isFinite(row.thiem_drawdown_est_m));
  if (thiemRows.length) {
    charts.push(miniChart(scale, {
      ...opts, unit: 'm',
      title: 'افت برآوردی Thiem در هر گزینه',
      note: 'برآورد غربالگری تحلیلی؛ خط افقی حد افت مجاز است.',
      ref: Number.isFinite(payload.drawdown_limit_m) ? { y: payload.drawdown_limit_m, label: `حد افت ${num(payload.drawdown_limit_m)} m` } : null,
      points: thiemRows.map(row => ({
        key: row.layout_id, x: row.distance_m, y: row.thiem_drawdown_est_m,
        tone: row.thiem_drawdown_ratio > 1 ? 'bad' : row.thiem_drawdown_ratio >= 0.85 ? 'warn' : 'ok',
        label: `${num(row.distance_m)} m: ${num(row.thiem_drawdown_est_m)} m (نسبت ${num(row.thiem_drawdown_ratio)})`,
      })),
    }));
  }
  const spec = a.comparability?.metric_spec;
  const metricRows = rows.filter(row => Number.isFinite(row.metric_value));
  if (metricRows.length) {
    charts.push(miniChart(scale, {
      ...opts, unit: spec?.unit || '',
      title: `مقدار ثبت‌شده شاخص ${spec?.name ?? ''}`,
      note: 'فقط اجراهای قابل‌مقایسه؛ خط افقی حد پذیرش است.',
      ref: spec ? { y: spec.limit, label: `${spec.pass_if === 'lte' ? '≤' : '≥'} ${num(spec.limit)} ${spec.unit}` } : null,
      points: metricRows.map(row => ({
        key: row.layout_id, x: row.distance_m, y: row.metric_value,
        tone: row.signed_margin >= 0 ? 'ok' : 'bad',
        label: `${num(row.distance_m)} m: ${num(row.metric_value)} (حاشیه ${num(row.signed_margin, 3)})`,
      })),
    }));
  }
  const ddRows = rows.filter(row => Number.isFinite(row.drawdown_m));
  if (ddRows.length) {
    charts.push(miniChart(scale, {
      ...opts, unit: 'm',
      title: 'افت ثبت‌شده در اجراها',
      note: 'خروجی حل‌گر که ثبت کرده‌اید؛ خط افقی حد افت مجاز است.',
      ref: Number.isFinite(payload.drawdown_limit_m) ? { y: payload.drawdown_limit_m, label: `حد افت ${num(payload.drawdown_limit_m)} m` } : null,
      points: ddRows.map(row => ({
        key: row.layout_id, x: row.distance_m, y: row.drawdown_m,
        tone: row.hydraulic_margin == null ? 'neutral' : row.hydraulic_margin >= 0 ? 'ok' : 'bad',
        label: `${num(row.distance_m)} m: ${num(row.drawdown_m)} m`,
      })),
    }));
  }
  return charts;
}
