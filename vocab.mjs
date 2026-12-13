// Persian presentation vocabulary for BCOS v5.4 output codes.
// Labels describe engine codes; they never change what the engine decided.

const faDigits = '۰۱۲۳۴۵۶۷۸۹';
export const fa = value => String(value).replace(/\d/g, d => faDigits[d]);

export function num(value, digits = 2) {
  if (value == null || !Number.isFinite(Number(value))) return '—';
  const n = Number(value);
  const abs = Math.abs(n);
  if (abs !== 0 && (abs >= 1e6 || abs < 1e-3)) return n.toExponential(2).replace('e+', 'e');
  return new Intl.NumberFormat('en', { maximumFractionDigits: digits, useGrouping: abs >= 10000 }).format(n);
}

export const goals = {
  first_acceptable: ['اولین گزینه قابل‌قبول', 'به محض اولین اجرای بررسی‌شده‌ای که هر دو معیار را پاس کند، جست‌وجو متوقف می‌شود.'],
  meet_spacing_goal: ['رسیدن به فاصله هدف یا کمتر', 'فقط گزینه‌های کوتاه‌تر یا مساوی سقف هدف پروژه برای توقف معتبرند.'],
  shortest_listed: ['کوتاه‌ترین فاصله قابل‌قبول', 'پس از اولین پاس، موتور فاصله‌های کوتاه‌تر را تا رسیدن به گام معنادار می‌کاود.'],
};

export const profiles = {
  conservative: 'محافظه‌کارانه',
  balanced: 'متعادل',
  space_constrained: 'زمین محدود',
};

export const startBias = { neutral: 'متعادل', wider: 'بازتر', shorter: 'کوتاه‌تر' };
export const media = { porous: 'متخلخل', fractured: 'شکاف‌دار', unknown: 'نامعلوم' };
export const passIf = { lte: 'کمتر یا مساوی حد (≤)', gte: 'بیشتر یا مساوی حد (≥)' };

export const quality = {
  checked: ['بررسی‌شده', '✓'],
  invalid: ['نامعتبر / همگرا نشده', '⊘'],
  unknown: ['بررسی‌نشده', '?'],
};
export const outcome = {
  pass: ['پاس', '✓'],
  fail: ['رد', '✕'],
  unknown: ['نامعلوم', '?'],
};
export const failCause = {
  unknown: 'نامعلوم',
  self_interference: 'تداخل حرارتی خود دوبلت',
  external_boundary: 'مرز یا چاه همسایه بیرونی',
};

export const actions = {
  first_test: ['اولین آزمون مدل', 'نزدیک‌ترین گزینه فهرست‌شده به لنگر فیزیکی برای نخستین اجرای حل‌گر انتخاب شده است. نتیجه آن هنوز نامعلوم است.'],
  first_test_with_advisories: ['اولین آزمون مدل، با هشدار باز', 'گزینه شروع انتخاب شده، اما هشدارهای سایت باز است و باید هم‌زمان بررسی شود.'],
  cold_start_shortlist: ['شروع از لنگر فیزیکی', 'فهرست چیدمانی وارد نشده است. این فاصله و پنجره، مرجع فیزیکی موتور برای اولین اجراست؛ محل تأییدشده چاه نیست.'],
  test_first_in_scope: ['اولین گزینه در محدوده', 'نتایج قبلی گزینه واجد شرایطی را پوشش نمی‌دهد؛ گزینه آزموده‌نشده نزدیک لنگر فیزیکی انتخاب شده است.'],
  test_decision_option: ['آزمون گزینه داخل هدف', 'گزینه‌ای در محدوده سقف هدف برای بررسی مستقیم هدف انتخاب شده است.'],
  test_wider_at_cap: ['آزمون در سقف مجاز', 'بازترین فاصله مجاز در محدودیت فعلی برای آزمون انتخاب شده است.'],
  test_shorter_without_extrapolation: ['آزمون کوتاه‌تر، بدون برون‌یابی', 'گزینه کوتاه‌تر برای ارزیابی در حل‌گر انتخاب شده؛ این پیش‌بینی پاس نیست.'],
  test_shorter_avoid_external_boundary: ['کوتاه‌تر برای دوری از مرز بیرونی', 'رد حرارتی ناشی از مرز یا چاه همسایه بوده؛ فاصله کوتاه‌تر برای فاصله‌گرفتن از آن آزموده می‌شود.'],
  test_alternative_corridor: ['آزمون کریدور جایگزین', 'کریدور فعلی به نتیجه نرسیده؛ گزینه‌ای در کریدور دیگر انتخاب شده است.'],
  split_local_candidates: ['تقسیم بازه محلی', 'گزینه‌ای داخل بازه میان دو نتیجه آزموده‌شده انتخاب شده است؛ نتیجه داخل بازه هنوز نامعلوم است.'],
  probe_shorter_secant: ['کاوش کوتاه‌تر با برون‌یابی خطی محلی', 'با دو نتیجه کمّی، موتور فاصله کوتاه‌تر را نزدیک حد معیار تخمین زده است؛ این فقط هدایت جست‌وجوست.'],
  probe_shorter_for_hydraulic_relief: ['کاوش کوتاه‌تر برای کاهش افت', 'شکست هیدرولیکی ثبت شده؛ یک کاوش کوتاه‌تر برای کاهش افت سطح آب پیشنهاد شده است.'],
  probe_ushape_valley: ['کاوش دره پاسخ U-شکل', 'رد در فاصله کوتاه و بلند ثبت شده؛ ناحیه میانی آزموده می‌شود.'],
  jump_wider_secant: ['پرش بازتر با برون‌یابی خطی محلی', 'با نتایج کمّی، فاصله بازتر نزدیک حد معیار تخمین زده شده است.'],
  confirm_next_variable: ['بازبینی متغیر بعدی', 'پیش از تغییر فاصله، جهت، بار یا متغیر بهره‌برداری را بررسی کنید.'],
  provisional_below_floor_test: ['آزمون تشخیصی زیر کف سیاست', 'این فاصله زیر کف سیاست یک‌بعدی است و فقط برای تشخیص در حل‌گر پیشنهاد شده؛ تأیید طراحی نیست.'],
  provisional_urban_tight_test: ['آزمون موقت رده فشرده شهری', 'فاصله در رده فشرده است و فقط با شبیه‌سازی کامل یا داده تکمیلی قابل اتکاست.'],
  stop_goal_met: ['هدف محقق شد — آزمون فاصله متوقف', 'یک اجرای قابل‌مقایسه و بررسی‌شده هر دو معیار و هدف فاصله را برآورده کرده است. موتور آزمون تازه‌ای پیشنهاد نمی‌کند.'],
  stop_goal_met_with_advisories: ['هدف محقق شد — هشدارها باز است', 'آزمون فاصله متوقف می‌شود، اما هشدارهای باز باید در بازبینی تخصصی بررسی شود. این تأیید سایت نیست.'],
  stop_listed_search: ['گزینه فهرست‌شده دیگری نمانده', 'گزینه آزموده‌نشده معناداری در محدوده باقی نمانده است. کوتاه‌ترین پاس گزارش‌شده، بهینه سراسری نیست.'],
  stop_bracket_exhausted: ['بازه بیش از این تقسیم‌پذیر نیست', 'گزینه فهرست‌شده‌ای داخل بازه نتایج باقی نمانده است.'],
  stop_tolerance_reached: ['به دقت گام معنادار رسیدید', 'فاصله‌های باقی‌مانده کمتر از گام معنادار با هم اختلاف دارند؛ ادامه جست‌وجو ارزش تصمیمی ندارد.'],
  site_review_first: ['ابتدا بازبینی سایت', 'یک محدودیت سخت مدل یا گیت ریسک، پیشنهاد عادی فاصله را متوقف کرده است. پاس‌های قبلی گواهی معتبر نیستند.'],
  reconcile_evidence: ['رفع تعارض نتایج', 'برای یک چیدمان، نتایج بررسی‌شده با هم ناسازگارند. پیش از آزمون تازه، آن‌ها را تطبیق دهید.'],
  review_existing_runs: ['تکمیل اجراهای موجود', 'اجراهای نامعتبر، ناقص یا بررسی‌نشده باید پیش از انتخاب فاصله تازه کامل شوند.'],
  review_layout_identity: ['بازبینی هویت چیدمان', 'نتایج متضاد در فاصله یکسان؛ چیدمان‌ها را با شناسه و کریدور تفکیک کنید.'],
  review_layout_or_goal: ['بازبینی چیدمان یا محدودیت', 'هیچ چیدمان فهرست‌شده‌ای در سقف زمین یا هدف فعلی جا نمی‌گیرد.'],
  review_layout_or_operation: ['بازبینی چیدمان یا بهره‌برداری', 'گزینه آزموده‌نشده معناداری در محدوده نمانده است. سقف، جهت یا تقسیم دبی را بازبینی کنید.'],
  review_nonmonotone: ['پاسخ غیریکنوا', 'رد حرارتی در فاصله بازتر از یک پاس ثبت شده است؛ رابطه یکنوا را فرض نکنید.'],
  review_external_interference: ['بازبینی تداخل بیرونی', 'شکست‌ها به مرز یا همسایه بیرونی نسبت داده شده‌اند؛ جهت یا محل کریدور را بازبینی کنید.'],
  test_shorter_alternative_corridor: ['آزمون کوتاه‌تر در کریدور جایگزین', 'بازه کریدور فعلی به دقت گام رسیده، اما در کریدور دیگر هنوز گزینه کوتاه‌تر آزموده‌نشده وجود دارد.'],
  test_shorter_near_limit: ['آزمون کوتاه‌تر با گام محتاطانه', 'پاس فعلی حاشیه امن کمی تا مرز پذیرش دارد؛ یک پله محتاطانه به سمت فاصله کوتاه‌تر بررسی می‌شود.'],
  probe_shorter_large_margin: ['کاوش کوتاه‌تر با گام بلندتر', 'پاس فعلی حاشیه امن بزرگی دارد؛ برای محصورکردن مرز گذار، فاصله کوتاه‌تر با گام بزرگ‌تر کاوش می‌شود.'],
  probe_shorter_continuous: ['کاوش کوتاه‌تر در بازه پیوسته', 'هنوز شکست حرارتی پایین‌دست ثبت نشده؛ فاصله کوتاه‌تر برای تعیین مرز پایین آزموده می‌شود.'],
  probe_shorter_midpoint: ['کاوش نقطه میانی گزینه‌های کوتاه‌تر', 'نقطه میانی گزینه‌های کوتاه‌تر باقی‌مانده برای یافتن سریع‌تر مرز پایین آزموده می‌شود.'],
  test_wider: ['آزمون فاصله بازتر', 'نزدیک‌ترین گزینه بازتر بالای شکست حرارتی ثبت‌شده برای اجرای بعدی انتخاب شده است.'],
  test_wider_near_limit: ['آزمون بازتر نزدیک مرز پذیرش', 'شکست ثبت‌شده کسری اندکی نسبت به حد معیار دارد؛ یک پله ملایم به سمت فاصله بازتر آزموده می‌شود.'],
  jump_wider_large_deficit: ['پرش به فاصله بازتر (کسری بزرگ)', 'شکست ثبت‌شده فاصله زیادی تا حد معیار دارد؛ لنگر اولیه رها شده و پرش به فاصله‌های بازتر انجام می‌شود.'],
  jump_wider_escalated: ['پرش پله‌ای به فاصله بازتر', 'چند شکست حرارتی در این کریدور ثبت شده؛ جست‌وجو با گام بزرگ‌تر برای محصورکردن پاسخ باز می‌شود.'],
  review_insensitive_spacing: ['حساسیت ناچیز به فاصله', 'بازکردن فاصله نتیجه را بهتر نکرده است؛ جریان زمینه، جهت یا شناوری را بررسی کنید.'],
  review_site_or_hydraulics: ['بازبینی سایت یا هیدرولیک', 'تغییر فاصله به‌تنهایی راه‌حل قابل اتکایی برای شکست هیدرولیکی نیست.'],
};

export const origins = {
  cold_start_physics: 'لنگر فیزیکی شروع',
  constraint: 'محدودیت فاصله',
  data_gap: 'کمبود شواهد',
  evidence_conflict: 'تعارض شواهد',
  external_boundary: 'مرز یا همسایه بیرونی',
  goal_satisfied: 'هدف محقق شده',
  hydraulic: 'هیدرولیک',
  hydraulic_precheck: 'پیش‌بررسی هیدرولیکی Thiem',
  hydraulic_relief: 'کاهش افت هیدرولیکی',
  layout_geometry: 'هندسه چیدمان',
  layout_resolution: 'تفکیک گزینه‌ها',
  model_or_heterogeneity: 'مدل یا ناهمگنی',
  model_or_site: 'مدل یا سایت',
  policy: 'سیاست غربالگری',
  policy_floor_diagnostic: 'تشخیص زیر کف سیاست',
  search: 'جست‌وجوی فاصله',
  search_exhausted: 'پایان گزینه‌ها',
  thermal: 'حرارتی',
  urban_tight_tier: 'رده فشرده شهری',
  envelope: 'پوشش مدل',
  screening_risk_gate: 'گیت ریسک غربالگری',
};

export const limiting = {
  no_model_runs_yet: 'هنوز اجرای مدلی ثبت نشده',
  open_advisories: 'هشدارهای باز',
  none: 'بدون عامل محدودکننده',
  untested_candidate: 'گزینه آزموده‌نشده',
  diagnostic_below_policy_floor: 'آزمون تشخیصی زیر کف',
  below_policy_floor_provisional: 'موقت زیر کف سیاست',
  cap_below_policy_floor: 'سقف زیر کف سیاست',
  hard_spacing_cap: 'سقف سخت فاصله',
  conflicting_runs_same_layout: 'نتایج متضاد یک چیدمان',
  orientation_or_layout_effect: 'اثر جهت یا هندسه چیدمان',
  non_monotonic_thermal_response: 'پاسخ حرارتی غیریکنوا',
  missing_hydraulic_evidence: 'نتیجه هیدرولیکی ثبت نشده',
  unresolved_runs: 'اجراهای حل‌نشده',
  unresolved_run_in_interval: 'اجرای حل‌نشده داخل بازه',
  unresolved_cap_run: 'اجرای حل‌نشده در سقف',
  unresolved_viable_layout: 'گزینه واجد شرایط حل‌نشده',
  unresolved_alternative_corridor_run: 'اجرای حل‌نشده کریدور جایگزین',
  unresolved_shorter_run: 'اجرای کوتاه‌تر حل‌نشده',
  unresolved_wider_run: 'اجرای بازتر حل‌نشده',
  unresolved_ushape_run: 'اجرای حل‌نشده در دره U',
  unresolved_hydraulic_relief_probe: 'کاوش کاهش افت حل‌نشده',
  no_untested_options_in_scope: 'گزینه آزموده‌نشده‌ای نمانده',
  no_viable_shorter_options: 'گزینه کوتاه‌تر قابل‌قبولی نمانده',
  tolerance_reached: 'رسیدن به گام معنادار',
  search_step_resolution_reached: 'رسیدن به گام شبکه',
  search_nodes_exhausted: 'گره‌های جست‌وجو تمام شده',
  search_space_exhausted: 'فضای جست‌وجو تمام شده',
  cap_failed_thermally: 'رد حرارتی در سقف',
  no_grid_node_below_untested_cap: 'گره شبکه‌ای زیر سقف نیست',
  no_listed_option_in_bracket: 'گزینه‌ای داخل بازه نیست',
  neighbor_or_boundary_interference: 'تداخل همسایه یا مرز',
  no_shorter_room_below_external_boundary: 'جایی زیر مرز بیرونی نمانده',
  u_shape_window_collapsed: 'پنجره U بسته شده',
  u_shape_window_exhausted: 'پنجره U تمام شده',
  no_wider_room_left: 'جای بازتری نمانده',
  no_wider_option_left: 'گزینه بازتری نمانده',
  zero_or_negative_spacing_sensitivity: 'حساسیت صفر یا منفی به فاصله',
  drawdown_or_hydraulic_failure: 'افت یا شکست هیدرولیکی',
  calibrated_thiem_relief_insufficient: 'کاهش فاصله بر پایه افت کالیبره‌شده کافی نیست',
  tight_simulation_only: 'رده فشرده — نیازمند تأیید با حل‌گر',
  tight_data_needed: 'رده فشرده — نیازمند تکمیل داده سایت',
};

export const validity = {
  screened_ok: ['غربال‌شده', 'ok'],
  caution: ['احتیاط', 'warn'],
  data_needed: ['داده ناکافی', 'warn'],
  high_risk: ['ریسک بالا', 'bad'],
  out_of_envelope: ['خارج از پوشش مدل', 'bad'],
  blocked: ['مسدود', 'bad'],
  review: ['نیازمند بازبینی', 'warn'],
  incomplete: ['شواهد ناقص', 'warn'],
  conflict: ['تعارض شواهد', 'bad'],
  anomaly: ['ناهنجاری', 'warn'],
  exhausted: ['جست‌وجو تمام شده', 'neutral'],
  verified_in_series: ['تأییدشده در همین سری', 'ok'],
  conditional_unstamped_series_only: ['مشروط؛ اجرای بدون مهر', 'warn'],
  user_asserted_3d_risk_override: ['ادعای کاربر: حل‌گر سه‌بعدی', 'warn'],
  diagnostic_below_policy_floor: ['تشخیصی زیر کف سیاست', 'warn'],
  unverified_cap: ['سقف تأییدنشده', 'warn'],
};

export const viability = {
  screened_ok: 'غربال‌شده بدون هشدار',
  caution: 'احتیاط — هشدار باز',
  data_needed: 'داده سایت ناکافی',
  high_risk: 'ریسک بالا — گیت غربالگری',
  out_of_envelope: 'خارج از پوشش مدل',
};

export const spacing = {
  too_close: ['زیر کف سیاست', 'bad'],
  tight_simulation_only: ['فشرده — فقط با شبیه‌سازی', 'warn'],
  tight_data_needed: ['فشرده — داده ناقص', 'warn'],
  check: ['بین کف و هدف', 'neutral'],
  meets_target: ['در محدوده هدف سیاست', 'ok'],
  far: ['بازتر از هدف', 'neutral'],
  out_of_envelope: ['خارج از پوشش مدل', 'bad'],
};

export const roles = {
  primary_probe: 'آزمون اصلی',
  parallel_alternative_corridor: 'کریدور جایگزین موازی',
  bracket_trisection_complement: 'مکمل تقسیم بازه',
  cold_start_wider_hedge: 'پوشش بازتر شروع',
  cold_start_shorter_probe: 'کاوش کوتاه‌تر شروع',
  inward_deeper_probe: 'کاوش کوتاه‌تر',
  intermediate_interval_probe: 'کاوش میانی',
  ushape_interior_complement: 'مکمل داخل دره U',
  outward_wider_hedge: 'پوشش بازتر',
};

export const stageLabels = {
  layout_option: 'گزینه فهرست‌شده',
  engineer_initiated_run: 'اجرای خارج از فهرست',
  tested_run: 'اجرای ثبت‌شده',
  policy_floor: 'کف سیاست',
  policy_target: 'هدف سیاست',
  wider_test: 'آزمون بازتر',
  constraint_cap: 'سقف محدودیت',
  preferred: 'مدنظر مهندس',
};

export function evidence(code) {
  const map = {
    untested: ['آزموده‌نشده', 'untested'],
    pass: ['پاس کامل', 'pass'],
    conflict: ['تعارض نتایج', 'conflict'],
    'fail(thermal+hydraulic)': ['رد حرارتی و هیدرولیکی', 'fail'],
    'fail(thermal)': ['رد حرارتی', 'fail'],
    'fail(thermal:self_interference)': ['رد حرارتی — تداخل خودی', 'fail'],
    'fail(thermal:external_boundary)': ['رد حرارتی — مرز بیرونی', 'fail'],
    'fail(hydraulic_only,thermal_pass)': ['رد هیدرولیکی؛ حرارتی پاس', 'fail'],
    'fail(hydraulic)': ['رد هیدرولیکی', 'fail'],
    'partial(thermal_pass,hyd_unknown)': ['حرارتی پاس؛ هیدرولیکی نامعلوم', 'partial'],
    'invalid(non_convergent)': ['نامعتبر / همگرا نشده', 'invalid'],
    unresolved: ['حل‌نشده', 'partial'],
  };
  return map[code] ?? [code, 'partial'];
}

export const hydraulicStatus = {
  exceeds_limit_est: ['برآورد بالاتر از حد', 'bad'],
  near_limit_est: ['برآورد نزدیک حد', 'warn'],
  within_limit_est: ['برآورد در حد مجاز', 'ok'],
  not_computed: ['محاسبه نشده', 'neutral'],
};

export const fieldNames = {
  volume_m3: 'حجم فصلی', flow_m3_s: 'دبی تزریق', injection_days: 'روزهای تزریق', load_factor: 'ضریب بار',
  thickness_m: 'ضخامت آبخوان', screen_m: 'طول اسکرین', well_radius_m: 'شعاع چاه', exposure_days: 'مدت مواجهه',
  caq_j_m3_k: 'ظرفیت گرمایی آبخوان', conductivity_w_m_k: 'رسانندگی گرمایی', injection_c: 'دمای تزریق',
  ambient_c: 'دمای آبخوان', temperatures_c: 'دمای تزریق و آبخوان', darcy_m_year: 'شار دارسی زمینه',
  flow_angle_deg: 'زاویه جریان نسبت به محور دوبلت', balance_ratio: 'نسبت تعادل فصلی', medium: 'نوع محیط',
  kh_m_day: 'هدایت هیدرولیکی افقی', drawdown_limit_m: 'حد افت مجاز', kh_m_day_and_drawdown_limit_m: 'هدایت هیدرولیکی و حد افت',
  peak_flow_m3_s: 'دبی اوج', eflh_hours: 'ساعات بار کامل معادل', kh_kv: 'نسبت ناهمسانی Kh/Kv',
  series_id: 'شناسه سری', model_version: 'نسخه مدل', horizon_years: 'افق شبیه‌سازی', criteria: 'متن معیار',
  metric_name: 'نام شاخص', metric_unit: 'واحد شاخص', metric_limit: 'حد شاخص', pass_if: 'شرط پاس',
};

export const voiStatus = { assumed_default: 'پیش‌فرض موتور', unverified: 'واردنشده' };

const thiemMeasurement = 'Kh (m/day) و حد افت را وارد کنید تا پیش‌بررسی هیدرولیکی Thiem فعال شود.';
export const measurement = {
  'Refine aquifer volumetric heat capacity from porosity and mineral composition.': 'ظرفیت گرمایی حجمی را از تخلخل و ترکیب کانی‌ها دقیق کنید.',
  'Refine bulk thermal conductivity if plume is small or aquifer is thin.': 'اگر پلوم کوچک یا آبخوان نازک است، رسانندگی گرمایی را دقیق کنید.',
  'Provide Kh (m/day) and drawdown_limit_m (m) to enable analytical Thiem hydraulic pre-check.': thiemMeasurement,
  'Specify max allowable drawdown_limit_m (m) to activate Thiem hydraulic pre-check.': 'حد افت مجاز را وارد کنید تا پیش‌بررسی Thiem فعال شود.',
  'Estimate regional hydraulic gradient i and Kh (q = Kh * i) to quantify advective plume washout.': 'گرادیان هیدرولیکی منطقه و Kh را برآورد کنید (q = Kh·i) تا شست‌وشوی پلوم کمّی شود.',
  'Determine regional groundwater flow direction relative to doublet axis to reduce axial washout.': 'جهت جریان زمینه نسبت به محور دوبلت را تعیین کنید.',
  'Check annual heating vs cooling load ratio to avoid multi-year thermal drift.': 'نسبت بار گرمایش به سرمایش سالانه را بررسی کنید.',
  'Confirm porous vs fractured lithology from borehole logs before trusting 1D cylinder screening.': 'متخلخل یا شکاف‌دار بودن را از لاگ گمانه تأیید کنید.',
  'Specify both injection_c and ambient_c to verify >=4 C envelope, thermal contrast, and buoyancy tilt.': 'دمای تزریق و آبخوان را وارد کنید تا حد ۴ درجه، اختلاف دما و شناوری بررسی شود.',
  'Specify ambient_c and raise injection_c >= 4 C.': 'دمای آبخوان را وارد کنید و دمای تزریق را حداقل ۴ درجه بگذارید.',
  'Specify injection_c and verify site ambient_c >= 4 C.': 'دمای تزریق را وارد و دمای آبخوان ≥ ۴ درجه را تأیید کنید.',
  'Specify planned well screen length screen_m (>= 0.05 m); partial penetration widens R_th and increases drawdown.': 'طول اسکرین چاه (حداقل ۰٫۰۵ متر) را مشخص کنید؛ نفوذ جزئی شعاع حرارتی و افت را افزایش می‌دهد.',
  'Specify planned well screen length screen_m; partial penetration widens R_th and increases drawdown.': 'طول اسکرین چاه را مشخص کنید؛ نفوذ جزئی شعاع حرارتی و افت را افزایش می‌دهد.',
};

export function translateMeasurement(text) {
if (!text || typeof text !== 'string') return null;
const t = text.trim();
if (t === 'Specify planned well screen length screen_m (>= 0.05 m); partial penetration widens R_th and increases drawdown.') {
return '\u0637\u0648\u0644 \u0627\u0633\u06a9\u0631\u06cc\u0646 \u0686\u0627\u0647 (\u062d\u062f\u0627\u0642\u0644 \u06f0\u066c\u06f0\u06f5 \u0645\u062a\u0631) \u0631\u0627 \u0645\u0634\u062e\u0635 \u06a9\u0646\u06cc\u062f\u061b \u0646\u0641\u0648\u0630 \u062c\u0632\u0626\u06cc \u0634\u0639\u0627\u0639 \u062d\u0631\u0627\u0631\u062a\u06cc \u0648 \u0627\u0641\u062a \u0631\u0627 \u0627\u0641\u0632\u0627\u06cc\u0634 \u0645\u06cc\u200c\u062f\u0647\u062f.';
}
const m = /^Specify ambient_c \(holding known injection_c=([^)]+?)\s*fixed\) to verify contrast and buoyancy\.?$/i.exec(t);
if (m) {
const val = m[1].replace(/\s*C$/i, '').trim();
return `\u062f\u0645\u0627\u06cc \u0637\u0628\u06cc\u0639\u06cc \u0622\u0628\u062e\u0648\u0627\u0646 \u0631\u0627 (\u0628\u0627 \u062b\u0627\u0628\u062a \u0646\u06af\u0647\u200c\u062f\u0627\u0634\u062a\u0646 \u062f\u0645\u0627\u06cc \u062a\u0632\u0631\u06cc\u0642 \u0645\u0639\u0644\u0648\u0645 ${val} \u00b0C) \u0628\u0631\u0627\u06cc \u0628\u0631\u0631\u0633\u06cc \u0627\u062e\u062a\u0644\u0627\u0641 \u062f\u0645\u0627 \u0648 \u0634\u0646\u0627\u0648\u0631\u06cc \u0648\u0627\u0631\u062f \u06a9\u0646\u06cc\u062f.`;
}
return null;
}
export const whatChanges = {
  'Record first checked model run.': 'نخستین اجرای بررسی‌شده مدل را ثبت کنید.',
  'Run first simulation at next_distance_m (or any custom point inside window).': 'اولین شبیه‌سازی را در فاصله پیشنهادی (یا هر نقطه داخل پنجره) اجرا کنید.',
  'Run numerical solver at next_distance_m (or within recommended_window_m).': 'حل‌گر عددی را در فاصله پیشنهادی یا داخل پنجره پیشنهادی اجرا کنید.',
  'Run numerical solver at next_distance_m (or within recommended_window_m) and review physical levers.': 'حل‌گر را در فاصله پیشنهادی اجرا و اهرم‌های فیزیکی را بازبینی کنید.',
  'Review advisories / Thiem lever before or alongside first simulation.': 'هشدارها و اهرم Thiem را پیش از اولین شبیه‌سازی یا هم‌زمان با آن بررسی کنید.',
  'Goal complete; proceed to detailed design confirmation.': 'هدف کامل است؛ به تأیید طراحی تفصیلی بروید.',
  'Address open advisories in specialist review.': 'هشدارهای باز را در بازبینی تخصصی رفع کنید.',
  'Reconcile conflicting checked runs.': 'اجراهای بررسی‌شده متضاد را تطبیق دهید.',
  'Supply structured `layouts` with `corridor_id`.': 'چیدمان‌های شناسه‌دار با کریدور وارد کنید.',
  'Investigate heterogeneity/paleochannel or tag external_boundary.': 'ناهمگنی یا کانال قدیمی را بررسی کنید، یا علت را «مرز بیرونی» ثبت کنید.',
  'Record hydraulic outcome for partial thermal pass.': 'نتیجه هیدرولیکی اجرای دارای پاس حرارتی را ثبت کنید.',
  'Complete or re-check unresolved runs.': 'اجراهای حل‌نشده را کامل یا دوباره بررسی کنید.',
  'Resolve invalid or incomplete runs at review_m.': 'اجراهای نامعتبر یا ناقص در فاصله‌های بازبینی را حل کنید.',
  'Resolve invalid/incomplete run at review_m.': 'اجرای نامعتبر یا ناقص در فاصله بازبینی را حل کنید.',
  'Fix solver convergence or complete check at review_m.': 'همگرایی حل‌گر را درست یا بررسی را در فاصله بازبینی کامل کنید.',
  'Add finer layout options if further refinement is needed.': 'اگر دقت بیشتر لازم است، گزینه‌های ریزتر اضافه کنید.',
  'Relax cap, revise layout, or split flow.': 'سقف را بازتر، چیدمان را بازبینی یا دبی را تقسیم کنید.',
  'Refinement complete within step resolution.': 'پالایش در حد گام معنادار کامل است.',
  'Refinement complete at spacing search increment.': 'پالایش در حد گام شبکه کامل است.',
  'Extend screen, reduce pumping rate, or split flow across well pairs.': 'اسکرین را بلندتر، دبی را کمتر یا جریان را میان چند جفت چاه تقسیم کنید.',
  'Switch to a site-specific 3D solver workflow outside the 1D porous cylinder envelope.': 'به گردش کار حل‌گر سه‌بعدی ویژه سایت بروید؛ این مورد خارج از پوشش مدل یک‌بعدی است.',
  'Resolve 1D screening risk (orientation/schedule) or explicitly assert 3D solver containment.': 'ریسک غربالگری (جهت یا برنامه بهره‌برداری) را رفع کنید یا مهار آن را با حل‌گر سه‌بعدی صریحاً اعلام کنید.',
  'Verify tight cap in solver or apply flow-splitting lever.': 'سقف تنگ را در حل‌گر بررسی یا اهرم تقسیم دبی را اعمال کنید.',
  'Test in 3D solver to verify whether 1D floor is overly conservative, or apply levers.': 'با حل‌گر سه‌بعدی بررسی کنید آیا کف یک‌بعدی بیش از حد محافظه‌کارانه است، یا اهرم‌ها را اعمال کنید.',
  'Verify tight spacing in solver and complete missing site data.': 'فاصله فشرده را در حل‌گر بررسی و داده سایت را کامل کنید.',
  'Relax spacing cap, change orientation, or split doublets.': 'سقف فاصله، جهت یا تعداد دوبلت‌ها را بازبینی کنید.',
  'Relax decision_max_m, change orientation, or split doublets.': 'سقف هدف، جهت یا تعداد دوبلت‌ها را بازبینی کنید.',
  'Relax cap, refine step, or split doublets.': 'سقف را بازتر، گام را ریزتر یا دوبلت‌ها را تقسیم کنید.',
  'Relax cap, change orientation, or split doublets.': 'سقف، جهت یا تعداد دوبلت‌ها را بازبینی کنید.',
  'Test shorter spacing or switch orientation.': 'فاصله کوتاه‌تر یا جهت دیگر را بیازمایید.',
  'Split doublets or relocate corridor away from neighbor.': 'دوبلت‌ها را تقسیم یا کریدور را از همسایه دور کنید.',
  'Split flow across smaller doublets or change corridor orientation.': 'جریان را میان دوبلت‌های کوچک‌تر تقسیم یا جهت کریدور را عوض کنید.',
  'Split doublets or change orientation.': 'دوبلت‌ها را تقسیم یا جهت را عوض کنید.',
  'Add intermediate layout near valley or split doublets.': 'گزینه میانی نزدیک دره اضافه یا دوبلت‌ها را تقسیم کنید.',
  'Relax land cap, change orientation, or split doublets.': 'سقف زمین، جهت یا تعداد دوبلت‌ها را بازبینی کنید.',
  'Add wider options, change orientation, or split doublets.': 'گزینه‌های بازتر اضافه، جهت را عوض یا دوبلت‌ها را تقسیم کنید.',
  'Check drift/orientation/buoyancy rather than widening further.': 'به‌جای بازکردن بیشتر، جریان زمینه، جهت و شناوری را بررسی کنید.',
};

export function translateWhatChanges(text) {
  if (!text) return null;
  if (Object.hasOwn(whatChanges, text)) return whatChanges[text];
  let m = /^Lower grid_step_m to test ([^s]+) m directly or relax cap.$/.exec(text);
  if (m) return `گام شبکه را کوچک‌تر کنید تا سقف ${m[1]} m مستقیماً آزموده شود، یا سقف را بازتر کنید.`;
  m = /^Supply intermediate layout near ([^s]+) m or accept ([^s]+) m.$/.exec(text);
  if (m) return `یک چیدمان میانی نزدیک ${m[1]} m تعریف کنید یا فاصله ${m[2]} m را بپذیرید.`;
  return null;
}

const rules = [
  [/^thiem_hydraulic_precheck_exceeds_limit\(([\d.]+)m>([\d.]+)m\)/, m => `برآورد افت Thiem (${m[1]} m) از حد مجاز (${m[2]} m) بیشتر است؛ پیش از فاصله‌گذاری، طول اسکرین یا تعداد دوبلت را بازبینی کنید.`],
  [/^thiem_hydraulic_precheck_near_limit\(([\d.]+)m\/([\d.]+)m\)/, m => `برآورد افت Thiem (${m[1]} m) نزدیک حد مجاز (${m[2]} m) است.`],
  [/^comparability_not_fully_stamped_on_(\d+)_runs/, m => `${fa(m[1])} اجرا بدون مهر اثرانگشت است و فقط با شناسه سری تطبیق داده شده؛ شواهد آن‌ها مشروط است.`],
  [/^(\d+)_historical_runs_excluded_as_non_comparable/, m => `${fa(m[1])} اجرای قبلی به‌دلیل تغییر شرایط، نامقایسه‌پذیر و از تصمیم کنار گذاشته شده است.`],
  [/^(\d+)_quarantined_runs_share_physics_fingerprint_can_reevaluate_from_raw/, m => `${fa(m[1])} اجرای قرنطینه‌شده با همان فیزیک، از داده خام قابل ارزیابی مجدد است.`],
  [/^(\d+)_runs_rethresholded_from_raw_metrics/, m => `${fa(m[1])} اجرا با آستانه جدید از داده خام ارزیابی مجدد شده است.`],
  [/^(\d+)_runs_excluded_below_physical_well_separation\(([\d.]+)m\)/, m => `${fa(m[1])} اجرا زیر حداقل جدایی فیزیکی چاه‌ها (${m[2]} m) است و کنار گذاشته شد.`],
  [/^user_asserted_3d_override_active_not_solver_verified\((.+)\)$/, m => `گیت ریسک غربالگری با ادعای کاربر درباره حل‌گر سه‌بعدی نادیده گرفته شده؛ موتور این را تأیید نکرده است (${m[1]}).`],
  [/^user_asserted_3d_override_for_1d_screening_risk_gates$/, () => 'ادعای کاربر: ریسک غربالگری یک‌بعدی در حل‌گر سه‌بعدی مهار شده است.'],
  [/^passed_below_1d_policy_floor\(([\d.]+)m<([\d.]+)m\)/, m => `پاس در ${m[1]} m زیر کف سیاست یک‌بعدی (${m[2]} m) است.`],
  [/^(?:below_1d_policy_floor_probe|below_policy_floor_probe)\(([\d.]+)m<([\d.]+)m\)/, m => `کاوش پیشنهادی ${m[1]} m زیر کف سیاست (${m[2]} m) است و فقط جنبه تشخیصی دارد.`],
  [/^secondary_batch_probe_below_1d_policy_floor\(([\d.]+)m<([\d.]+)m\)/, m => `آزمون موازی دوم (${m[1]} m) زیر کف سیاست (${m[2]} m) است.`],
  [/^urban_tight_tier_probe\(([a-z_]+),([\d.]+)m\)/, m => `کاوش ${m[2]} m در رده فشرده شهری است (${spacing[m[1]]?.[0] ?? m[1]}).`],
  [/^suspect_flow_unit_flow_m3_s\(([^)]+)_m3_s\)/, m => `دبی ${m[1]} m³/s بسیار زیاد است؛ مطمئن شوید واحد m³/h، L/s یا m³/day نیست.`],
  [/^suspect_peak_flow_unit\(([^)]+)_m3_s\)/, m => `دبی اوج ${m[1]} m³/s بسیار زیاد است؛ واحد را بررسی کنید.`],
  [/^extreme_seasonal_volume\(([^)]+)_m3\)/, m => `حجم فصلی ${m[1]} m³ بسیار بزرگ است؛ مطمئن شوید چندساله یا بر حسب لیتر نیست.`],
  [/^meaningful_step_clamped_to_grid_step_m\(([\d.]+)_m\)/, m => `گام معنادار به گام شبکه (${m[1]} m) محدود شد.`],
  [/^continuous_step_aligned_to_grid_step_m\(([\d.]+)_m,step=([\d.]+)_m\)/, m => `گام جست‌وجوی پیوسته ${m[1]} m و هم‌راستا با گام شبکه ${m[2]} m است.`],
  [/^continuous_step_default_0\.10_R_full\(([\d.]+)_m\)/, m => `گام معنادار پیش‌فرض: ۰٫۱ شعاع حرارتی (${m[1]} m).`],
  [/^caq_default_([\d.]+)_MJ_m3_K$/, m => `ظرفیت گرمایی آبخوان پیش‌فرض موتور: ${m[1]} MJ/(m³·K)`],
  [/^lambda_default_([\d.]+)_W_m_K$/, m => `رسانندگی گرمایی پیش‌فرض موتور: ${m[1]} W/(m·K)`],
  [/^exposure_default_([\d.]+)_days$/, m => `مدت مواجهه پیش‌فرض موتور: ${m[1]} روز`],
  [/^peak_flow_estimated_from_([\d.]+)h_eflh$/, m => `دبی اوج از ${m[1]} ساعت بار کامل معادل برآورد شده است.`],
  [/^kh_kv_default_([\d.]+)_for_thiem_estimate$/, m => `نسبت Kh/Kv پیش‌فرض ${m[1]} برای برآورد Thiem`],
  [/^series_id_mismatch\((.*)!=(.*)\)$/, m => `سری متفاوت (${m[1]} ≠ ${m[2]})`],
  [/^minor_grid_jitter_smoothed\(([^)]+)m->([^)]+)m,dm=([^)]+)\)$/, m => `نوسان جزئی شبکه عددی بین ${m[1]} تا ${m[2]} m (Δحاشیه = ${m[3]}) هموار شد.`],
];

const fixed = {
  fractured_outside_porous_cylinder_envelope: 'محیط شکاف‌دار خارج از پوشش مدل استوانه‌ای متخلخل است.',
  zero_temperature_contrast: 'اختلاف دمای تزریق و آبخوان صفر است.',
  temperature_below_4c_freezing_or_density_inversion: 'دمای زیر ۴ درجه: خطر یخ‌زدگی یا وارونگی چگالی.',
  temperature_below_4c_or_zero_contrast: 'دمای زیر ۴ درجه یا اختلاف دمای صفر',
  mt_ht_regime_above_40c_buoyancy_k_sensitive: 'دمای بالاتر از ۴۰ درجه: شناوری و رسانندگی اثر بیشتری دارند.',
  pressurized_ht_above_95c_specialist_review: 'دمای بالاتر از ۹۵ درجه: بازبینی تخصصی سامانه تحت فشار لازم است.',
  extreme_ambient_drift_review_site_and_orientation: 'جریان زمینه بسیار شدید است؛ سایت و جهت دوبلت را بازبینی کنید.',
  high_total_drift_mitigated_by_perpendicular_angle_verify_single_well_eta: 'جریان زمینه زیاد است اما زاویه عمود اثر محوری را کم کرده؛ بازده تک‌چاه را بررسی کنید.',
  elevated_ambient_drift_orient_perpendicular_to_flow: 'جریان زمینه قابل‌توجه است؛ محور دوبلت را عمود بر جریان قرار دهید.',
  severe_seasonal_imbalance_review_schedule: 'عدم تعادل فصلی شدید است؛ برنامه بهره‌برداری را بازبینی کنید.',
  moderate_seasonal_imbalance: 'عدم تعادل فصلی متوسط',
  high_conductive_loss_small_or_thin_plume: 'اتلاف رسانشی زیاد: پلوم کوچک یا آبخوان نازک.',
  partial_screen_dual_geometry_sensitivity: 'اسکرین جزئی: نتیجه به هندسه اسکرین حساس است و هر دو حالت محاسبه شده.',
  temperatures_missing_contrast_and_buoyancy_unverified: 'دماها وارد نشده؛ اختلاف دما و شناوری تأیید نشده است.',
  ambient_darcy_flux_missing: 'شار دارسی زمینه وارد نشده است.',
  seasonal_balance_ratio_missing: 'نسبت تعادل فصلی وارد نشده است.',
  screen_length_missing_full_thickness_assumed: 'طول اسکرین وارد نشده؛ کل ضخامت فرض شده است.',
  medium_unverified_porous_assumed: 'نوع محیط تأیید نشده؛ متخلخل فرض شده است.',
  zero_ambient_drift_assumed: 'جریان زمینه صفر فرض شده',
  low_buoyancy_assumed: 'شناوری کم فرض شده',
  balanced_energy_assumed: 'تعادل انرژی فرض شده',
  thiem_hydraulic_precheck_exceeds_limit: 'پیش‌بررسی Thiem بالاتر از حد',
  model_version_mismatch: 'نسخه مدل متفاوت',
  horizon_years_mismatch: 'افق شبیه‌سازی متفاوت',
  medium_mismatch: 'نوع محیط متفاوت',
  metric_name_mismatch: 'نام شاخص متفاوت',
  metric_unit_mismatch: 'واحد شاخص متفاوت',
  criteria_mismatch: 'متن معیار متفاوت',
  drawdown_limit_m_mismatch: 'حد افت متفاوت',
  metric_limit_mismatch: 'حد شاخص متفاوت',
  pass_if_mismatch: 'شرط پاس متفاوت',
  physics_fingerprint_mismatch: 'اثرانگشت فیزیک متفاوت',
  criteria_fingerprint_mismatch: 'اثرانگشت معیار متفاوت',
  structured_threshold_changed_since_stamp: 'آستانه عددی پس از مهر تغییر کرده',
  unstructured_criteria_unverified_or_changed_since_stamp: 'متن معیار پس از مهر تغییر کرده یا تأیید نشده',
  context_fingerprint_mismatch: 'اثرانگشت شرایط متفاوت',
  baseline_structured_threshold_changed: 'آستانه عددی نسبت به مبنای پروژه تغییر کرده',
  baseline_unstructured_criteria_changed: 'متن معیار نسبت به مبنای پروژه تغییر کرده',
  baseline_context_fingerprint_mismatch_after_project_edit: 'ورودی‌های فیزیکی پس از مهر پروژه تغییر کرده',
  missing_full_comparability_stamp: 'مهر کامل مقایسه‌پذیری ندارد',
};

export function message(code) {
  if (code == null) return '';
  if (Object.hasOwn(fixed, code)) return fixed[code];
  for (const [pattern, render] of rules) {
    const match = pattern.exec(code);
    if (match) return render(match);
  }
  const mismatch = /^([a-z_0-9]+)_mismatch$/.exec(code);
  if (mismatch && fieldNames[mismatch[1]]) return `${fieldNames[mismatch[1]]} متفاوت`;
  return null;
}

export const levers = [
  [/^Flow splitting: (\d+) smaller doublets reduce policy floor to ([\d.]+) m \(fits within ([\d.]+) m/, m => `تقسیم دبی: ${fa(m[1])} دوبلت کوچک‌تر کف سیاست را به ${m[2]} m می‌رساند و در ${m[3]} m جا می‌شود؛ فاصله میان دوبلت‌ها را بررسی کنید.`],
  [/^Flow splitting to (\d+) doublets rejected: smaller R_th \(([\d.]+) m\) triggers (.+)\.$/, m => `تقسیم دبی به ${fa(m[1])} دوبلت رد شد: شعاع حرارتی کوچک‌تر (${m[2]} m) گیت «${message(m[3]) ?? m[3]}» را فعال می‌کند.`],
  [/^Flow splitting to (\d+) doublets skipped/, m => `تقسیم دبی به ${fa(m[1])} دوبلت بررسی نشد: حجم تقسیم‌شده خارج از دامنه ارزیابی است.`],
  [/^Flow splitting up to (\d+) doublets cannot bring floor under ([\d.]+) m/, m => `حتی با ${fa(m[1])} دوبلت، کف سیاست زیر ${m[2]} m نمی‌آید؛ تک‌چاه، آبخوان‌های چندلایه یا ظرفیت کمتر را بررسی کنید.`],
  [/^Measured hydraulic lever: recorded solver drawdown \(([\d.]+) m(?: at ([\d.]+) m)?\) exceeds limit \(([\d.]+) m\); extend screen or split peak flow across ~(\d+) well pairs\.$/, m => `افت ثبت‌شده حل‌گر (${m[1]} m${m[2] ? ` در ${m[2]} m` : ''}) از حد (${m[3]} m) بیشتر است؛ اسکرین را بلندتر یا دبی اوج را میان حدود ${fa(m[4])} جفت چاه تقسیم کنید.`],
  [/^Hydraulic lever: Thiem drawdown estimate \(([\d.]+) m\) exceeds limit \(([\d.]+) m\); extend screen or split peak flow across ~(\d+) well pairs\.$/, m => `برآورد افت Thiem (${m[1]} m) از حد (${m[2]} m) بیشتر است؛ اسکرین را بلندتر یا دبی اوج را میان حدود ${fa(m[3])} جفت چاه تقسیم کنید.`],
];

export function lever(text) {
  for (const [pattern, render] of levers) {
    const match = pattern.exec(text);
    if (match) return render(match);
  }
  return null;
}

export function pick(dictionary, code) {
  const value = dictionary[code];
  if (value == null) return code ?? '—';
  return Array.isArray(value) ? value[0] : value;
}
