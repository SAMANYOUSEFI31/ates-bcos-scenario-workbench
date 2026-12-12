export const goals = {
  first_acceptable: 'اولین گزینه قابل‌قبول',
  meet_spacing_goal: 'رسیدن به فاصله هدف یا کمتر',
  shortest_listed: 'جست‌وجوی فاصله کوتاه‌تر میان گزینه‌های فهرست‌شده',
};

export const quality = {
  checked: '✓ بررسی‌شده',
  invalid: '× نامعتبر',
  unknown: '؟ بررسی‌نشده',
};

export const outcome = {
  pass: '✓ پاس',
  fail: '× رد',
  unknown: '؟ نامعلوم / بررسی نشده',
};

export const margin = {
  near: 'نزدیک به حد',
  far: 'دور از حد',
  unknown: 'نامعلوم',
};

export const actions = {
  cold_start_shortlist: ['مرجع شروع هندسی', 'هنوز چیدمان قابل بررسی فهرست نشده است. این فاصله فقط مرجع هندسی موتور است؛ محل تأییدشده چاه یا پیشنهاد قابل اجرا نیست.'],
  first_test: ['آزمون نخست از فهرست مهندس', 'این چیدمان از میان گزینه‌های فهرست‌شده برای نخستین اجرای حل‌گر انتخاب شده است؛ نتیجه آن هنوز نامعلوم است.'],
  first_test_with_advisories: ['آزمون نخست با هشدار باز', 'گزینه از فهرست مهندس انتخاب شده است. هشدارهای سایت همچنان باز هستند و باید جداگانه بررسی شوند.'],
  provisional_urban_tight_test: ['آزمون مشروط در فاصله محدود', 'قاعده فاصله‌گذاری این گزینه را در گروه نیازمند بررسی حل‌گر یا داده تکمیلی قرار می‌دهد؛ این برچسب شکست فیزیکی نیست.'],
  supply_layout_options: ['فهرست چیدمان را وارد کنید', 'برای انتخاب محل قابل حفاری، گزینه‌های قابل بررسی مهندس لازم است. مرجع هندسی جای فهرست چیدمان را نمی‌گیرد.'],
  review_layout_or_goal: ['بازبینی چیدمان یا سقف‌ها', 'هیچ چیدمان فهرست‌شده‌ای در محدودیت‌های سخت فعلی جا نمی‌گیرد.'],
  site_review_first: ['ابتدا مانع سایت را بررسی کنید', 'یک محدودیت سخت سایت یا دامنه مدل، پیشنهاد عادی فاصله را متوقف کرده است؛ حتی اگر سابقه پاس وجود داشته باشد.'],
  reconcile_evidence: ['شواهد متناقض را تطبیق دهید', 'برای یک شناسه چیدمان، نتیجه‌های بررسی‌شده با هم ناسازگارند. پیش از آزمون تازه شواهد را بازبینی کنید.'],
  review_layout_identity: ['هویت چیدمان را روشن کنید', 'نتیجه‌های متفاوت در فاصله یکسان نشان می‌دهند که فاصله به‌تنهایی هویت چیدمان را مشخص نمی‌کند. شناسه یا جهت چیدمان را تفکیک کنید.'],
  review_nonmonotone: ['روند فاصله قابل فرض نیست', 'رد حرارتی در فاصله‌ای بازتر از یک پاس حرارتی ثبت شده است؛ رابطه یکنواخت فاصله و نتیجه را فرض نکنید.'],
  stop_goal_met_with_advisories: ['توقف آزمون فاصله؛ هشدارها بازند', 'یک اجرای قابل‌مقایسه و بررسی‌شده هر دو معیار را برای هدف این سری پاس کرده است. موتور فاصله تازه پیشنهاد نمی‌کند؛ هشدارهای باز تأیید سایت نیستند.'],
  stop_goal_met: ['توقف؛ هدف این سری محقق شد', 'یک اجرای قابل‌مقایسه و بررسی‌شده هر دو معیار و هدف فاصله را برآورده کرده است. موتور آزمون تازه پیشنهاد نمی‌کند.'],
  review_site_or_hydraulics: ['بازبینی هیدرولیک یا سایت', 'تغییر فاصله به‌تنهایی راه‌حل قابل اتکایی برای شکست هیدرولیکی ثبت‌شده نیست.'],
  review_existing_runs: ['شواهد اجراهای قبلی را کامل کنید', 'اجرای ناقص، نامعتبر یا بررسی‌نشده مبنای پاس یا رد کامل نیست. موتور فاصله تازه نمی‌سازد.'],
  stop_listed_search: ['توقف جست‌وجوی فهرست‌شده', 'گزینه معنادار آزموده‌نشده‌ای در فهرست باقی نمانده است. این به معنی بهینه سراسری نیست.'],
  test_decision_option: ['آزمون گزینه داخل هدف', 'گزینه فهرست‌شده در محدوده هدف برای بررسی مستقیم هدف انتخاب شده است؛ پیشنهاد موتور پیش‌بینی پاس نیست.'],
  confirm_next_variable: ['متغیر بعدی را بازبینی کنید', 'پیش از انتخاب فاصله دیگر، جهت، بار یا متغیر عملیاتی را بررسی کنید.'],
  review_layout_or_operation: ['بازبینی چیدمان یا بهره‌برداری', 'گزینه بازتر آزموده‌نشده‌ای در فهرست باقی نمانده است؛ فاصله‌های کوتاه‌ترِ آزموده‌نشده شکست محسوب نمی‌شوند.'],
  stop_tolerance_reached: ['توقف؛ به دقت معنادار رسیدید', 'فاصله بین رد حرارتی و پاس حرارتی به گام معنادار تعیین‌شده رسیده است. گزینه‌های کوتاه‌ترِ موکول‌شده آزموده نشده‌اند.'],
  stop_bracket_exhausted: ['توقف؛ فهرست داخل بازه تمام شد', 'بین نتایج حرارتی، گزینه فهرست‌شده‌ای برای آزمون نمانده است. گزینه‌های موکول‌شده رد نشده‌اند.'],
  split_local_candidates: ['آزمون گزینه‌ای در بازه محلی', 'موتور یک گزینه فهرست‌شده داخل بازه نتایج حرارتی را برای آزمون بعدی انتخاب کرده است؛ نتیجه داخل بازه هنوز معلوم نیست.'],
  test_shorter_without_extrapolation: ['آزمون گزینه کوتاه‌تر', 'یک گزینه کوتاه‌ترِ فهرست‌شده برای ارزیابی در حل‌گر انتخاب شده است؛ این انتخاب برون‌یابی یا پیش‌بینی پاس نیست.'],
  test_shorter_near_boundary: ['گام کوتاه‌تر نزدیک مرز', 'نتیجه حرارتی قبلی نزدیک حد گزارش شده؛ گزینه کوتاه‌تر بعدی برای بررسی انتخاب شده است.'],
  probe_shorter_margin_far: ['بررسی فاصله‌های کوتاه‌تر', 'با توجه به حاشیه حرارتی ثبت‌شده، یک گزینه از میان فاصله‌های کوتاه‌تر انتخاب شده است.'],
  probe_shorter_escalated: ['بررسی میانی فاصله‌های کوتاه‌تر', 'چند پاس بدون ثبت رد حرارتی وجود دارد؛ گزینه میانی برای ایجاد شواهد بیشتر انتخاب شده است.'],
  probe_shorter_midpoint: ['آزمون میانی فاصله‌های کوتاه‌تر', 'از میان چند گزینه کوتاه‌تر، گزینه میانی انتخاب شده است.'],
  test_wider_near_boundary: ['یک گام بازتر نزدیک مرز', 'نتیجه حرارتی قبلی نزدیک حد بوده؛ گزینه بازتر بعدی برای آزمون انتخاب شده است.'],
  jump_wider_margin_far: ['آزمون فاصله بازتر', 'حاشیه حرارتی ثبت‌شده انتخاب گزینه بازتر را هدایت کرده است؛ نتیجه هنوز نامعلوم است.'],
  jump_wider_escalated: ['گام بازتر برای ایجاد بازه', 'چند رد حرارتی ثبت شده‌اند؛ گزینه بازتر برای ایجاد شواهد مرزی انتخاب شده است.'],
  test_wider: ['آزمون گزینه بازتر', 'یک گزینه فهرست‌شده بازتر از رد حرارتی ثبت‌شده انتخاب شده است؛ فاصله‌های کوتاه‌تر به‌طور کلی رد نشده‌اند.'],
  test_first_in_scope: ['شروع در محدوده گزینه‌ها', 'یک گزینه آزموده‌نشده از فهرست و نزدیک به مرجع فیزیکی برای شروع انتخاب شده است.'],
  diagnostic_below_floor_test: ['آزمون تشخیصی با مجوز صریح', 'موتور فقط به‌دلیل فعال‌بودن اجازه تشخیصی، گزینه زیر کف سیاست را نشان می‌دهد. این تأیید طراحی نیست.'],
  review_below_policy_floor: ['بازبینی کف سیاست فاصله', 'گزینه باقی‌مانده زیر کف سیاست فاصله است. بدون اجازه تشخیصی، موتور آن را به‌عنوان آزمون عادی پیشنهاد نمی‌کند.'],
};

export const spacing = {
  out_of_envelope: 'بیرون از دامنه قاعده',
  too_close: 'کمتر از کف قاعده',
  tight_data_needed: 'فاصله محدود؛ داده لازم',
  tight_simulation_only: 'فاصله محدود؛ نیازمند حل‌گر',
  check: 'نیازمند بررسی',
  meets_target: 'در محدوده مرجع',
  far: 'بالاتر از مرجع',
  unknown: 'نامعلوم',
};

export const evidence = {
  untested: 'آزموده‌نشده',
  pass: 'پاس کامل ثبت‌شده',
  'fail(thermal+hydraulic)': 'رد حرارتی و هیدرولیکی ثبت‌شده',
  'fail(thermal)': 'رد حرارتی ثبت‌شده',
  'fail(hydraulic)': 'رد هیدرولیکی ثبت‌شده',
  'partial(thermal_pass,hyd_unknown)': 'پاس حرارتی؛ هیدرولیک نامعلوم',
  unresolved: 'نیازمند بررسی؛ نتیجه کامل نیست',
  conflict: 'نتایج متناقض',
};

const alertText = {
  fractured_outside_porous_cylinder_envelope: 'محیط شکاف‌دار خارج از دامنه هندسی محیط متخلخل موتور است.',
  temperature_outside_normal_4_3_policy: 'دما خارج از دامنه عادی سیاست هندسی است.',
  zero_temperature_contrast: 'اختلاف دمای تزریق و محیط صفر است.',
  high_drift_review_orientation: 'رانش محیطی بالاست؛ جهت چیدمان نیازمند بازبینی است.',
  severe_imbalance_review_schedule: 'عدم تعادل فصلی شدید است؛ برنامه بهره‌برداری نیازمند بازبینی است.',
  temperature_below_4c_freezing_or_density_inversion: 'دمای کمتر از ۴ درجه، خطر انجماد یا وارونگی چگالی دارد.',
  extreme_ambient_drift_review_site_and_orientation: 'رانش محیطی بسیار زیاد است؛ سایت و جهت چیدمان را بازبینی کنید.',
  mt_ht_regime_above_40c_buoyancy_k_sensitive: 'دمای بالای ۴۰ درجه به اثر شناوری و حساسیت به تراوایی وابسته است.',
  pressurized_ht_above_95c_specialist_review: 'دمای بالای ۹۵ درجه به بازبینی تخصصی سامانه پرفشار نیاز دارد.',
  elevated_ambient_drift_orient_perpendicular_to_flow: 'رانش محیطی بالاست؛ جهت‌گیری نسبت به جریان را بررسی کنید.',
  moderate_seasonal_imbalance: 'عدم تعادل فصلی متوسط است؛ برنامه بهره‌برداری را بررسی کنید.',
  high_conductive_loss_small_or_thin_plume: 'اتلاف رسانشی بالا یا پهنه حرارتی کوچک/نازک است.',
  partial_screen_dual_geometry_sensitivity: 'اسکرین جزئی است؛ حساسیت دو هندسه در خروجی موتور جداگانه آمده است.',
};

const missingText = {
  medium_unverified_porous_assumed: 'نوع محیط نامعلوم است؛ محاسبه با فرض محیط متخلخل انجام شده.',
  temperatures_missing_contrast_and_buoyancy_unverified: 'دماها وارد نشده‌اند؛ اختلاف دما و شناوری نامعلوم است.',
  ambient_darcy_flux_missing: 'سرعت دارسی محیط وارد نشده است.',
  seasonal_balance_ratio_missing: 'نسبت تعادل فصلی وارد نشده است.',
  screen_length_missing_full_thickness_assumed: 'طول اسکرین وارد نشده؛ ضخامت کامل فرض شده است.',
};

export function humanAlert(key) {
  return alertText[key] ?? `هشدار موتور: ${key}`;
}

export function humanMissing(key) {
  return missingText[key] ?? `داده بررسی‌نشده موتور: ${key}`;
}

export function comparison(project, analysis) {
  const rows = new Map();
  const keyFor = (layoutId, distance) => layoutId || `dist:${distance}`;
  function include(distance, layoutId = null) {
    const key = keyFor(layoutId, distance);
    if (!rows.has(key)) rows.set(key, {
      key, layoutId, distance, runs: [], roles: [], stage: null,
      listed: false, preferred: false, next: false, reference: false,
    });
    return rows.get(key);
  }

  const hasEngineerLayouts = !!(project.layouts?.length || project.layout_options_m?.length);
  for (const stage of analysis?.stage3 ?? []) {
    const row = include(stage.distance_m, stage.layout_id);
    row.stage = stage;
    row.roles.push(...(stage.labels ?? []));
    if (!hasEngineerLayouts) row.reference = true;
  }
  for (const distance of project.layout_options_m ?? []) include(distance).listed = true;
  for (const layout of project.layouts ?? []) {
    const row = include(layout.distance_m, layout.layout_id);
    row.listed = true;
  }
  if (project.preferred_m != null) {
    const match = [...rows.values()].find(row => row.distance === project.preferred_m);
    (match ?? include(project.preferred_m)).preferred = true;
  }

  for (const run of project.runs ?? []) {
    let row = run.layout_id ? rows.get(keyFor(run.layout_id, run.distance_m)) : null;
    if (!row) {
      const sameDistance = [...rows.values()].filter(candidate => candidate.distance === run.distance_m);
      row = sameDistance.length === 1 ? sameDistance[0] : include(run.distance_m, run.layout_id);
    }
    row.runs.push(run);
  }

  if (analysis?.next_distance_m != null) {
    let row = analysis.next_layout_id ? rows.get(keyFor(analysis.next_layout_id, analysis.next_distance_m)) : null;
    if (!row) {
      const sameDistance = [...rows.values()].filter(candidate => candidate.distance === analysis.next_distance_m);
      row = sameDistance.length === 1 ? sameDistance[0] : include(analysis.next_distance_m, analysis.next_layout_id);
    }
    if (analysis.action === 'cold_start_shortlist' && !hasEngineerLayouts) {
      row.reference = true;
    } else row.next = true;
  }

  for (const [key, label] of [
    ['deferred_m', 'موکول‌شده'],
    ['review_m', 'نیازمند بازبینی'],
    ['reported_pass_outside_goal_m', 'پاس گزارش‌شده بیرون از هدف'],
  ]) {
    for (const distance of analysis?.[key] ?? []) {
      const sameDistance = [...rows.values()].filter(candidate => candidate.distance === distance);
      (sameDistance[0] ?? include(distance)).roles.push(label);
    }
  }
  if (analysis?.shortest_reported_pass_m != null) {
    const row = [...rows.values()].find(candidate => candidate.distance === analysis.shortest_reported_pass_m);
    (row ?? include(analysis.shortest_reported_pass_m)).roles.push('کوتاه‌ترین پاس گزارش‌شده در محدوده');
  }

  return [...rows.values()]
    .sort((a, b) => a.distance - b.distance || String(a.layoutId ?? '').localeCompare(String(b.layoutId ?? '')))
    .map(row => ({
      ...row,
      outsideGoal: project.decision_max_m != null && row.distance > project.decision_max_m,
      outsideLand: project.land_max_m != null && row.distance > project.land_max_m,
    }));
}

export function splitCriteria(value = '') {
  const match = /^حرارتی: ([^\n]+)\nهیدرولیکی: ([^\n]+)$/.exec(value);
  return match
    ? { thermal_criterion: match[1], hydraulic_criterion: match[2], criteria_raw: '' }
    : { thermal_criterion: '', hydraulic_criterion: '', criteria_raw: value ?? '' };
}

export function joinCriteria(parts) {
  if (parts.thermal_criterion && parts.hydraulic_criterion) {
    return `حرارتی: ${parts.thermal_criterion}\nهیدرولیکی: ${parts.hydraulic_criterion}`;
  }
  return parts.criteria_raw || '';
}

export function newSeries(project, id) {
  return { ...project, series_id: id, runs: [], assume_local_thermal_order: false };
}

export function parseProject(raw) {
  const project = JSON.parse(raw.replace(/^\uFEFF/, ''));
  if (!project || typeof project !== 'object' || Array.isArray(project)) {
    throw new Error('JSON پروژه باید یک شیء باشد.');
  }
  for (const key of ['layout_options_m', 'layouts', 'runs']) {
    if (Object.hasOwn(project, key) && !Array.isArray(project[key])) throw new Error(`${key}: باید فهرست باشد.`);
  }
  if ((project.layout_options_m ?? []).some(x => !Number.isFinite(x))) {
    throw new Error('فهرست فاصله‌ها باید فقط شامل عدد باشد.');
  }
  if ((project.layouts ?? []).some(layout => !layout || typeof layout.layout_id !== 'string' ||
    !layout.layout_id.trim() || !Number.isFinite(layout.distance_m))) {
    throw new Error('هر چیدمان ساختاریافته باید layout_id متنی و distance_m عددی داشته باشد.');
  }
  if ((project.layouts?.length ?? 0) && (project.layout_options_m?.length ?? 0)) {
    throw new Error('فقط یکی از layouts یا layout_options_m را وارد کنید.');
  }
  if (project.criteria != null && typeof project.criteria !== 'string') {
    throw new Error('معیارهای سری باید متن باشند.');
  }
  if ((project.runs ?? []).some(run => !run || typeof run !== 'object' ||
    !Number.isFinite(run.distance_m) || run.series_id !== project.series_id ||
    !Object.hasOwn(quality, run.quality ?? 'unknown') ||
    !Object.hasOwn(outcome, run.thermal ?? 'unknown') ||
    !Object.hasOwn(outcome, run.hydraulic ?? 'unknown') ||
    !Object.hasOwn(margin, run.thermal_margin ?? 'unknown') ||
    (run.quality !== 'checked' && ((run.thermal ?? 'unknown') !== 'unknown' ||
      (run.hydraulic ?? 'unknown') !== 'unknown' || (run.thermal_margin ?? 'unknown') !== 'unknown')) ||
    ((run.thermal ?? 'unknown') === 'unknown' && (run.thermal_margin ?? 'unknown') !== 'unknown'))) {
    throw new Error('سابقه نامعتبر است: فاصله، شناسه سری و ترکیب کیفیت و نتیجه‌ها را بررسی کنید.');
  }
  return project;
}
