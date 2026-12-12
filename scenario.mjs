export const goals = {
  first_acceptable: 'اولین گزینه قابل‌قبول',
  meet_spacing_goal: 'رسیدن به فاصله هدف یا کمتر',
  shortest_listed: 'جست‌وجوی فاصله کوتاه‌تر میان گزینه‌های فهرست‌شده',
};
export const quality = { checked: '✓ بررسی‌شده', invalid: '× نامعتبر', unknown: '؟ بررسی‌نشده' };
export const outcome = { pass: '✓ پاس', fail: '× رد', unknown: '؟ نامعلوم / بررسی نشده' };
export const actions = {
  review_layout_or_goal: ['بازبینی چیدمان یا هدف', 'هیچ چیدمان فهرست‌شده‌ای در همه سقف‌های تعیین‌شده جا نمی‌گیرد.'],
  site_review_first: ['ابتدا بازبینی سایت', 'یک هشدار سایت یا محدودیت مدل مانع پیشنهاد عادی آزمون اول است.'],
  geometry_reference_only: ['مرجع هندسی، نه محل تأییدشده برای چاه', 'چیدمان قابل بررسی ثبت نشده است. این فاصله فقط مرجعی مشروط است و پیشنهاد اجرایی نیست.'],
  provisional_first_test: ['آزمون اولِ مشروط', 'داده سایت ناقص است یا فاصله زیر حد قاعده هندسی است. پیش از اجرا محدودیت‌های مربوط را بررسی کنید؛ این اختلاف شکست فیزیکی نیست.'],
  first_test: ['آزمون اول', 'اگر فاصله مدنظر در فهرست واجد شرایط باشد همان انتخاب می‌شود؛ در غیر این صورت نزدیک‌ترین گزینه مجاز به مرجع هندسی، بالای حد قاعده، انتخاب می‌شود.'],
  supply_layout_options: ['فهرست چیدمان‌ها را تکمیل کنید', 'نتایج مدل به‌تنهایی امکان جانمایی چاه را ثابت نمی‌کنند.'],
  reconcile_evidence: ['نتایج متناقض را بررسی کنید', 'در یک فاصله، نتایج بررسی‌شده یکسان نیستند.'],
  stop_goal_met: ['توقف: هدف سری برآورده شده', 'یک اجرای بررسی‌شده هر دو معیار و هدف فاصله را برآورده کرده است. برای این هدف آزمون بیشتری لازم نیست.'],
  review_nonmonotone: ['روند فاصله را فرض نکنید', 'در فاصله‌ای بازتر از یک پاس ثبت‌شده، رد حرارتی گزارش شده است.'],
  review_existing_runs: ['اجراهای قبلی را بازبینی کنید', 'اجرای ناقص، نامعتبر یا بررسی‌نشده نه رد حرارتی است و نه پاس کامل.'],
  review_site_or_hydraulics: ['بازبینی سایت یا هیدرولیک', 'تغییر فاصله لزوماً مشکل سایت یا رد هیدرولیکی را حل نمی‌کند.'],
  stop_listed_search: ['توقف جست‌وجوی فهرست', 'گزینه آزموده‌نشده با اختلاف معنادار در محدوده نمانده است. این نتیجه بهینه سراسری نیست.'],
  test_decision_option: ['آزمون یک گزینه در محدوده هدف', 'بازترین گزینه باقی‌مانده در سقف هدف را امتحان کنید. خارج از سقف نمی‌تواند این هدف را مستقیماً محقق کند؛ این انتخاب پیش‌بینی پاس نیست.'],
  stop_local_refinement: ['توقف بررسی بازه محلی', 'داخل بازه و در دقت تعیین‌شده آزمون مفید فهرست‌شده باقی نمانده است. گزینه‌های موکول‌شده رد نشده‌اند.'],
  split_local_candidates: ['آزمون میان گزینه‌های بازه محلی', 'گزینه‌های باقی‌مانده داخل بازه تقریباً نصف می‌شوند. نتیجه آزمون بعدی هنوز نامعلوم است.'],
  test_shorter_without_extrapolation: ['آزمون گزینه کوتاه‌تر', 'یک گزینه فهرست‌شده با فاصله‌ای به‌اندازه کافی کوتاه‌تر را بررسی کنید؛ شواهد برای برون‌یابی کافی نیست.'],
  confirm_next_variable: ['متغیر آزمون بعدی را تعیین کنید', 'رد حرارتی ثبت شده است. پیش از انتخاب فاصله بازتر، تغییر جهت یا بار را هم بررسی کنید.'],
  test_wider: ['آزمون یک گزینه بازتر', 'در میان گزینه‌های بازتر، نزدیک‌ترین گزینه به مرجع هندسی انتخاب شده؛ فاصله‌های کوتاه‌تر رد قطعی نیستند.'],
  review_layout_or_operation: ['بازبینی چیدمان یا بهره‌برداری', 'آزمون بازتری در فهرست باقی نمانده است؛ گزینه‌های کوتاه‌ترِ آزموده‌نشده رد قطعی نیستند.'],
  test_first_in_scope: ['شروع آزمون در محدوده', 'اجراهای پیشین چیدمان واجد شرایطی را پوشش نمی‌دهند. یک گزینه آزموده‌نشده نزدیک مرجع هندسی پیشنهاد شده است.'],
};
export const alerts = {
  fractured_outside_geometry_policy: 'محیط شکاف‌دار خارج از دامنه این قاعده هندسی است.',
  temperature_outside_normal_4_3_policy: 'دما خارج از دامنه عادی قاعده است.',
  zero_temperature_contrast: 'اختلاف دمای تزریق و محیط صفر است.',
  high_drift_review_orientation: 'رانش بالا است؛ جهت‌گیری را بازبینی کنید.',
  severe_imbalance_review_schedule: 'عدم تعادل شدید است؛ برنامه بهره‌برداری را بازبینی کنید.',
};

export function comparison(project, analysis) {
  const rows = new Map();
  function include(distance) {
    if (!rows.has(distance)) rows.set(distance, { distance, runs: [], roles: [] });
    return rows.get(distance);
  }
  for (const x of project.layout_options_m ?? []) include(x).listed = true;
  if (project.preferred_m != null) include(project.preferred_m).preferred = true;
  for (const run of project.runs ?? []) include(run.distance_m).runs.push(run);
  if (analysis?.next_distance_m != null) {
    include(analysis.next_distance_m)[analysis.action === 'geometry_reference_only' ? 'reference' : 'next'] = true;
  }
  for (const [key, label] of [
    ['deferred_m', 'موکول‌شده'], ['review_m', 'نیازمند بازبینی'],
    ['reported_pass_outside_goal_m', 'پاس گزارش‌شده بیرون از هدف'],
  ]) for (const x of analysis?.[key] ?? []) include(x).roles.push(label);
  if (analysis?.shortest_reported_pass_m != null) include(analysis.shortest_reported_pass_m).roles.push('کوتاه‌ترین پاس گزارش‌شده در محدوده');
  return [...rows.values()].sort((a, b) => a.distance - b.distance).map(row => ({
    ...row,
    outsideGoal: project.decision_max_m != null && row.distance > project.decision_max_m,
    outsideLand: project.land_max_m != null && row.distance > project.land_max_m,
  }));
}

export function splitCriteria(value = '') {
  const match = /^حرارتی: ([^\n]+)\nهیدرولیکی: ([^\n]+)\nافق: ([^\n]+)$/.exec(value);
  return match ? { thermal_criterion: match[1], hydraulic_criterion: match[2], horizon: match[3], combined: '' } :
    { thermal_criterion: '', hydraulic_criterion: '', horizon: '', combined: value ?? '' };
}

export function joinCriteria(parts) {
  return parts.combined || (parts.thermal_criterion && parts.hydraulic_criterion && parts.horizon
    ? `حرارتی: ${parts.thermal_criterion}\nهیدرولیکی: ${parts.hydraulic_criterion}\nافق: ${parts.horizon}` : '');
}

export function newSeries(project, id) {
  const next = { ...project, series_id: id, runs: [], assume_local_thermal_order: false };
  delete next.criteria;
  return next;
}

export function parseProject(raw) {
  const project = JSON.parse(raw.replace(/^\uFEFF/, ''));
  if (!project || typeof project !== 'object' || Array.isArray(project)) throw new Error('JSON پروژه باید یک شیء باشد.');
  for (const key of ['layout_options_m', 'runs']) {
    if (Object.hasOwn(project, key) && !Array.isArray(project[key])) throw new Error(`${key}: باید فهرست باشد.`);
  }
  if ((project.layout_options_m ?? []).some(x => !Number.isFinite(x))) throw new Error('فهرست چیدمان باید فقط شامل فاصله‌های عددی باشد.');
  if (project.criteria != null && typeof project.criteria !== 'string') throw new Error('معیارهای سری باید متن باشند.');
  if ((project.runs ?? []).some(r => !r || typeof r !== 'object' || !Number.isFinite(r.distance_m) || r.series_id !== project.series_id ||
      !Object.hasOwn(quality, r.quality ?? 'unknown') || !Object.hasOwn(outcome, r.thermal ?? 'unknown') ||
      !Object.hasOwn(outcome, r.hydraulic ?? 'unknown') ||
      (r.quality !== 'checked' && ((r.thermal ?? 'unknown') !== 'unknown' || (r.hydraulic ?? 'unknown') !== 'unknown')))) {
    throw new Error('سابقه نامعتبر است: فاصله، شناسه سری و ترکیب کیفیت و نتیجه‌ها را بررسی کنید.');
  }
  return project;
}
