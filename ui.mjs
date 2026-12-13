import { media, passIf, profiles, startBias } from './vocab.mjs';

const SVGNS = 'http://www.w3.org/2000/svg';
export const $ = id => document.getElementById(id);

function dress(node, props, kids) {
  for (const [key, value] of Object.entries(props ?? {})) {
    if (value == null || value === false) continue;
    if (key === 'text') node.textContent = value;
    else if (key.startsWith('on') && typeof value === 'function') node.addEventListener(key.slice(2), value);
    else if (key === 'dataset') Object.assign(node.dataset, value);
    else node.setAttribute(key, value === true ? '' : String(value));
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false || kid === '') continue;
    node.append(kid?.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return node;
}

export const h = (tag, props, ...kids) => dress(document.createElement(tag), props, kids);
export const s = (tag, props, ...kids) => dress(document.createElementNS(SVGNS, tag), props, kids);

export const pill = (text, tone = 'neutral', extra = {}) => h('span', { class: 'pill', 'data-tone': tone, ...extra }, text);
export const ltr = (text, cls = 'ltr') => h('bdi', { dir: 'ltr', class: cls }, text);
export const code = text => h('code', { dir: 'ltr', class: 'code' }, text);

export function card(title, props = {}, ...kids) {
  const { tools, sub, ...rest } = props;
  return h('section', { class: 'card', ...rest },
    title ? h('div', { class: 'card-head' }, h('div', null, h('h2', null, title), sub ? h('p', { class: 'muted' }, sub) : null), tools ?? null) : null,
    ...kids);
}

export function empty(title, text, ...actions) {
  return h('div', { class: 'empty' },
    h('span', { class: 'empty-mark', 'aria-hidden': 'true' }, '◇'),
    h('h3', null, title),
    text ? h('p', null, text) : null,
    actions.length ? h('div', { class: 'empty-actions' }, ...actions) : null);
}

export function toast(text, tone = 'ok') {
  const box = $('toast');
  box.textContent = text;
  box.dataset.tone = tone;
  box.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { box.hidden = true; }, 3200);
  toast.timer.unref?.();
}

export function ask({ title, body, confirm = 'تأیید', cancel = 'انصراف', danger = false, input = null }) {
  return new Promise(resolve => {
    const previous = document.activeElement;
    const field = input
      ? h('input', { type: 'text', class: 'modal-input', value: input.value ?? '', dir: input.ltr ? 'ltr' : null, 'aria-label': input.label })
      : null;
    const ok = h('button', { type: 'button', class: danger ? 'danger' : 'primary', 'data-modal': 'confirm' }, confirm);
    const no = h('button', { type: 'button', 'data-modal': 'cancel' }, cancel);
    const dialog = h('div', { class: 'modal', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'modal-title' },
      h('h2', { id: 'modal-title' }, title),
      body ? (typeof body === 'string' ? h('p', null, body) : body) : null,
      input?.label ? h('label', { class: 'modal-label' }, input.label) : null,
      field,
      h('div', { class: 'modal-actions' }, ok, no));
    const backdrop = h('div', { class: 'backdrop' }, dialog);
    const close = value => {
      backdrop.remove();
      document.removeEventListener('keydown', onKey, true);
      previous?.focus?.();
      resolve(value);
    };
    const onKey = event => {
      if (event.key === 'Escape') {
        event.preventDefault();
        close(input ? null : false);
      } else if (event.key === 'Enter' && field && document.activeElement === field) {
        event.preventDefault();
        ok.click();
      } else if (event.key === 'Tab') {
        const items = [...dialog.querySelectorAll('button, input')];
        const index = items.indexOf(document.activeElement);
        const next = event.shiftKey ? (index <= 0 ? items.length - 1 : index - 1) : (index + 1) % items.length;
        event.preventDefault();
        items[next].focus();
      }
    };
    ok.addEventListener('click', () => close(input ? field.value.trim() : true));
    no.addEventListener('click', () => close(input ? null : false));
    backdrop.addEventListener('click', event => { if (event.target === backdrop) close(input ? null : false); });
    document.body.append(backdrop);
    document.addEventListener('keydown', onKey, true);
    (field ?? ok).focus();
  });
}

export function parseNumber(raw) {
  const text = String(raw ?? '').trim()
    .replace(/[۰-۹]/g, d => '۰۱۲۳۴۵۶۷۸۹'.indexOf(d))
    .replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d))
    .replace(/[٫]/g, '.')
    .replace(/[٬,\s]/g, '');
  if (!text) return { empty: true };
  if (!/^[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?$/i.test(text)) return { error: 'یک عدد معتبر وارد کنید.' };
  return { value: Number(text) };
}

export const FIELDS = {
  volume_m3: { label: 'حجم تزریق فصلی', unit: 'm³', min: 0.001, max: 1e11, help: 'حجم یک فصل تزریق؛ نه چندساله و نه بر حسب لیتر.' },
  flow_m3_s: { label: 'دبی تزریق', unit: 'm³/s', min: 1e-10, max: 1000, help: 'متر مکعب بر ثانیه — نه m³/h یا L/s.' },
  injection_days: { label: 'روزهای تزریق', unit: 'روز', min: 0.001, max: 365 },
  load_factor: { label: 'ضریب بار', unit: '—', min: 0.05, max: 1, engineDefault: '1' },
  exposure_days: { label: 'مدت مواجهه حرارتی', unit: 'روز', min: 0.01, max: 365, engineDefault: 'روزهای تزریق یا 180' },
  thickness_m: { label: 'ضخامت آبخوان', unit: 'm', min: 0.05, max: 1e4, required: true },
  screen_m: { label: 'طول اسکرین', unit: 'm', min: 0.05, max: 1e4, engineDefault: 'کل ضخامت', help: 'اسکرین کوتاه‌تر از ضخامت، محاسبه هندسه دوگانه را فعال می‌کند.' },
  well_radius_m: { label: 'شعاع چاه', unit: 'm', min: 0.001, max: 5, engineDefault: '0.2' },
  medium: { label: 'نوع محیط', options: media },
  caq_j_m3_k: { label: 'ظرفیت گرمایی حجمی آبخوان', unit: 'J/(m³·K)', min: 1e5, max: 1e7, engineDefault: '2.5e6' },
  conductivity_w_m_k: { label: 'رسانندگی گرمایی', unit: 'W/(m·K)', min: 0.01, max: 20, engineDefault: '2.4' },
  injection_c: { label: 'دمای تزریق', unit: '°C', min: 0, max: 120 },
  ambient_c: { label: 'دمای طبیعی آبخوان', unit: '°C', min: 0, max: 120 },
  darcy_m_year: { label: 'شار دارسی زمینه', unit: 'm/year', min: 0, max: 1e5, help: 'صفر یعنی بدون جریان زمینه؛ خالی یعنی نامعلوم.' },
  flow_angle_deg: { label: 'زاویه جریان با محور دوبلت', unit: '°', min: 0, max: 90, help: '0 = موازی محور، 90 = عمود بر محور.' },
  balance_ratio: { label: 'نسبت تعادل فصلی', unit: '—', min: 0.01, max: 100, help: '1 یعنی گرمایش و سرمایش متعادل.' },
  kh_m_day: { label: 'هدایت هیدرولیکی افقی Kh', unit: 'm/day', min: 0.01, max: 1000 },
  drawdown_limit_m: { label: 'حد افت مجاز', unit: 'm', min: 0.05, max: 200, help: 'هم برای پیش‌بررسی Thiem و هم برای داوری افت ثبت‌شده هر اجرا.' },
  peak_flow_m3_s: { label: 'دبی اوج', unit: 'm³/s', min: 1e-8, max: 1000, engineDefault: 'دبی تزریق یا برآورد از ساعات بار' },
  eflh_hours: { label: 'ساعات بار کامل معادل', unit: 'h', min: 100, max: 8760, engineDefault: '1500' },
  kh_kv: { label: 'نسبت ناهمسانی Kh/Kv', unit: '—', min: 0.1, max: 1000, engineDefault: '3' },
  profile: { label: 'پروفایل سیاست غربالگری', options: profiles },
  goal: { label: 'هدف جست‌وجو', kind: 'goal' },
  decision_max_m: { label: 'سقف فاصله هدف پروژه', unit: 'm', min: 0.001, max: 1e9, help: 'جدا از سقف زمین: بیشترین فاصله‌ای که برای پروژه هدف است.' },
  start_bias: { label: 'جهت شروع جست‌وجو', options: startBias },
  land_max_m: { label: 'سقف فاصله زمین', unit: 'm', min: 0.001, max: 1e9, help: 'محدودیت فیزیکی قطعه زمین.' },
  preferred_m: { label: 'فاصله مدنظر مهندس', unit: 'm', min: 0.001, max: 1e9, help: 'در جست‌وجوی پیوسته به‌عنوان مرجع نمایش داده می‌شود؛ تأیید محل نیست.' },
  preferred_layout_id: { label: 'شناسه چیدمان مدنظر', kind: 'text', ltr: true, help: 'اگر در فهرست شناسه‌دار باشد، شروع از آن ترجیح داده می‌شود.' },
  batch_size: { label: 'تعداد اجرای موازی', kind: 'segmented', options: { 1: 'یک اجرا', 2: 'دو اجرای موازی' }, help: 'با ۲، اسلات دوم فقط وقتی پیشنهاد می‌شود که ارزش تصمیمی واقعی داشته باشد.' },
  meaningful_step_m: { label: 'گام معنادار فاصله', unit: 'm', min: 1e-4, max: 1e7, engineDefault: 'خودکار', help: 'اختلاف فاصله کمتر از این، ارزش آزمون جداگانه ندارد.' },
  grid_step_m: { label: 'گام یکنواخت شبکه', unit: 'm', min: 0.01, max: 1e5, help: 'فقط در جست‌وجوی پیوسته؛ پیشنهادها روی مضرب این گام قرار می‌گیرند.' },
  assume_local_thermal_order: { label: 'فرض روند حرارتی محلی', kind: 'bool', help: 'فقط جست‌وجو را هدایت می‌کند؛ تأیید فاصله یا مجوز برون‌یابی نیست.' },
  override_1d_risk_gates_with_3d_solver: { label: 'گیت‌های ریسک یک‌بعدی در حل‌گر سه‌بعدی مهار شده‌اند', kind: 'bool', danger: true, help: 'ادعای شما ثبت و در خروجی اعلام می‌شود؛ موتور آن را تأیید نمی‌کند. موانع پوشش مدل هرگز نادیده گرفته نمی‌شوند.' },
  series_id: { label: 'شناسه سری', kind: 'text', ltr: true, help: 'اجراهای سری دیگر هرگز در تصمیم این سری به کار نمی‌روند.' },
  model_version: { label: 'نسخه مدل عددی', kind: 'text', ltr: true },
  horizon_years: { label: 'افق شبیه‌سازی', unit: 'سال', min: 0.1, max: 200 },
  criteria: { label: 'متن معیار پذیرش', kind: 'textarea', ltr: true, placeholder: '10yr thermal breakthrough <= 1.5 K; drawdown <= 8 m', help: 'وقتی اجرایی ثبت شده باشد لازم است. تغییر آن، اجراهای قبلی را نامقایسه‌پذیر می‌کند.' },
  metric_name: { label: 'نام شاخص', kind: 'text', ltr: true, placeholder: 'breakthrough_dT', engineDefault: 'thermal_metric' },
  metric_unit: { label: 'واحد شاخص', kind: 'text', ltr: true, placeholder: 'K' },
  pass_if: { label: 'شرط پاس', options: { '': 'بدون داوری کمّی', ...passIf } },
  metric_limit: { label: 'حد شاخص', unit: '', min: -1e6, max: 1e6 },
  metric_scale: { label: 'مقیاس حاشیه نسبی', unit: '', min: 1e-6, max: 1e6, engineDefault: '|حد شاخص|', help: 'حاشیه = فاصله تا حد ÷ این مقیاس.' },
  strict_comparability: { label: 'فقط اجراهای مهرشده در تصمیم', kind: 'bool', help: 'اجرای بدون مهر اثرانگشت از تصمیم کنار گذاشته می‌شود.' },
  reevaluate_raw_on_policy_change: { label: 'ارزیابی مجدد از داده خام با آستانه جدید', kind: 'bool', help: 'اگر فیزیک و متن معیار یکسان و فقط آستانه عوض شده باشد، اجرا از مقدار خام دوباره داوری می‌شود.' },
  workbench_notes: { label: 'یادداشت پروژه', kind: 'textarea', help: 'فقط برای شماست و در تصمیم موتور اثری ندارد.' },
};

export const kindOf = spec => spec.kind ?? (spec.options ? 'select' : 'number');
export const SELECT_DEFAULT = { goal: 'first_acceptable', profile: 'balanced', start_bias: 'neutral', medium: 'unknown', pass_if: '', batch_size: 1 };

export const SECTIONS = {
  site: [
    { title: 'ذخیره‌سازی و بار', fields: ['@volume', 'volume_m3', 'flow_m3_s', 'injection_days', 'load_factor', 'exposure_days'] },
    { title: 'آبخوان و چاه', fields: ['thickness_m', 'screen_m', 'well_radius_m', 'medium', 'caq_j_m3_k', 'conductivity_w_m_k'] },
    { title: 'دما', fields: ['injection_c', 'ambient_c'], note: 'اختلاف دما و عدد شناوری از این دو مقدار محاسبه می‌شود.' },
    { title: 'جریان زمینه و تعادل فصلی', tag: 'ماهواره ۱ و ۲', fields: ['darcy_m_year', 'flow_angle_deg', 'balance_ratio'] },
    { title: 'پیش‌بررسی هیدرولیکی Thiem', tag: 'ماهواره ۳', fields: ['kh_m_day', 'drawdown_limit_m', 'peak_flow_m3_s', 'eflh_hours', 'kh_kv'], note: 'با وارد کردن Kh و حد افت فعال می‌شود.' },
    { title: 'سیاست غربالگری', fields: ['profile'], note: 'نسبت کف و هدف فاصله به شعاع حرارتی را تعیین می‌کند.' },
  ],
  goal: [
    { title: 'هدف جست‌وجو', wide: true, fields: ['goal', 'decision_max_m', 'start_bias'] },
    { title: 'گزینه‌های چیدمان', wide: true, custom: 'layouts' },
    { title: 'محدودیت زمین و ترجیح مهندس', fields: ['land_max_m', 'preferred_m', 'preferred_layout_id'] },
    { title: 'برنامه آزمون', fields: ['batch_size', 'meaningful_step_m', 'grid_step_m', 'assume_local_thermal_order', 'override_1d_risk_gates_with_3d_solver'] },
  ],
  criteria: [
    { title: 'هویت سری', fields: ['series_id', 'model_version', 'horizon_years'] },
    { title: 'معیار پذیرش', fields: ['criteria'] },
    { title: 'شاخص کمّی حرارتی', fields: ['metric_name', 'metric_unit', 'pass_if', 'metric_limit', 'metric_scale'], note: 'با حد و شرط پاس، موتور نتیجه حرارتی هر اجرا را از مقدار ثبت‌شده آن داوری می‌کند.' },
    { title: 'قواعد مقایسه‌پذیری', fields: ['strict_comparability', 'reevaluate_raw_on_policy_change'], custom: 'baseline' },
    { title: 'یادداشت پروژه', wide: true, fields: ['workbench_notes'] },
  ],
};

export const PAGE_OF = Object.fromEntries(Object.entries(SECTIONS).flatMap(([page, groups]) =>
  groups.flatMap(group => (group.fields ?? []).map(key => [key, page]))));
PAGE_OF['@layouts'] = 'goal';
PAGE_OF['@runs'] = 'runs';
PAGE_OF.volume_m3 = 'site';

export const ENGINE_ERRORS = [
  [/^Supply volume_m3 OR flow_m3_s \+ injection_days/, 'volume_m3', () => 'یا حجم فصلی را وارد کنید یا دبی و روزهای تزریق را؛ نه هر دو.'],
  [/^Supply volume_m3 OR both/, 'volume_m3', () => 'حجم فصلی، یا دبی همراه روزهای تزریق را وارد کنید.'],
  [/^decision_max_m is required only/, 'decision_max_m', () => 'سقف هدف فقط برای هدف «رسیدن به فاصله هدف» و در آن حالت حتماً لازم است.'],
  [/^Quantitative thermal evaluation requires BOTH/, 'metric_limit', () => 'برای داوری کمّی، هم حد شاخص و هم شرط پاس لازم است.'],
  [/^runs\[\]\.metric_value requires/, 'metric_limit', () => 'ثبت مقدار شاخص در اجراها، حد و شرط پاس پروژه را لازم دارد.'],
  [/^Supply either `layouts` or `layout_options_m`/, '@layouts', () => 'فقط یکی از فهرست ساده یا چیدمان‌های شناسه‌دار مجاز است.'],
  [/^Duplicate layout_id '(.+)'/, '@layouts', m => `شناسه چیدمان «${m[1]}» تکراری است.`],
  [/^layout_id: expected nonempty text/, '@layouts', () => 'شناسه یکی از چیدمان‌ها خالی است.'],
  [/^layouts\[/, '@layouts', () => 'فاصله یکی از چیدمان‌های شناسه‌دار معتبر نیست.'],
  [/^layout option: expected/, '@layouts', () => 'فاصله‌های فهرست باید عدد معتبر باشند.'],
  [/^(criteria): expected nonempty text/, 'criteria', () => 'با وجود اجرای ثبت‌شده، متن معیار پذیرش لازم است.'],
  [/^(series_id): expected nonempty text/, 'series_id', () => 'با وجود اجرای ثبت‌شده، شناسه سری لازم است.'],
  [/^runs\[(\d+)\]: thermal='(\w+)' contradicts metric_value/, '@runs', m => `اجرای ردیف ${Number(m[1]) + 1}: نتیجه حرارتی واردشده با مقدار شاخص و حد پروژه هم‌خوان نیست.`],
  [/^runs\[(\d+)\]: hydraulic='(\w+)' contradicts drawdown_m/, '@runs', m => `اجرای ردیف ${Number(m[1]) + 1}: نتیجه هیدرولیکی واردشده با افت ثبت‌شده و حد افت هم‌خوان نیست.`],
  [/^runs\[(\d+)\]: layout_id '(.+)' has distance_m=([^,]+), expected (.+)$/, '@runs', m => `اجرای ردیف ${Number(m[1]) + 1}: فاصله ثبت‌شده (${m[3]} m) برای چیدمان «${m[2]}» با فاصله تعریف‌شده آن (${m[4]} m) هم‌خوان نیست.`],
  [/^runs\[(\d+)\]: corridor_id '(.+)' contradicts layout '(.+)' corridor '(.+)'$/, '@runs', m => `اجرای ردیف ${Number(m[1]) + 1}: کریدور «${m[2]}» با کریدور چیدمان «${m[3]}» (${m[4]}) تناقض دارد.`],
  [/^runs\[(\d+)\]: layout_id '(.+)' has conflicting distance_m=/, '@runs', m => `اجرای ردیف ${Number(m[1]) + 1}: شناسه چیدمان «${m[2]}» در دو اجرای مختلف با دو فاصله متفاوت ثبت شده است.`],
  [/^runs\[(\d+)\]: layout_id '(.+)' has conflicting corridor_id=/, '@runs', m => `اجرای ردیف ${Number(m[1]) + 1}: شناسه چیدمان «${m[2]}» در دو اجرای مختلف با دو کریدور متفاوت ثبت شده است.`],
  [/^runs\[(\d+)\]: distance_m=([^\s]+) (?:in corridor '.+' )?matches multiple layouts/, '@runs', m => `اجرای ردیف ${Number(m[1]) + 1}: در فاصله ${m[2]} m بیش از یک چیدمان وجود دارد؛ شناسه چیدمان یا کریدور را مشخص کنید.`],
  [/^runs\[(\d+)\]\.pass_if must be/, '@runs', m => `اجرای ردیف ${Number(m[1]) + 1}: شرط پاس ثبت‌شده روی اجرا معتبر نیست.`],
  [/^runs\[(\d+)\]/, '@runs', m => `اجرای ردیف ${Number(m[1]) + 1} با قواعد موتور سازگار نیست.`],
  [/^medium must be one of/, 'medium', () => 'نوع محیط باید متخلخل، شکاف‌دار یا نامعلوم باشد.'],
  [/^Unknown start_bias/, 'start_bias', () => 'جهت شروع جست‌وجو معتبر نیست.'],
  [/^Unknown profile/, 'profile', () => 'پروفایل سیاست غربالگری معتبر نیست.'],
  [/^Unchecked or invalid runs cannot carry/, '@runs', () => 'اجرای نامعتبر یا بررسی‌نشده نمی‌تواند پاس/رد، علت شکست یا مقدار کمّی داشته باشد.'],
  [/^thermal_fail_cause is only valid/, '@runs', () => 'علت رد حرارتی فقط وقتی معتبر است که نتیجه حرارتی «رد» باشد.'],
  [/^Unknown run status/, '@runs', () => 'وضعیت یکی از اجراها ناشناخته است.'],
  [/^Unknown goal or profile/, 'goal', () => 'هدف یا پروفایل ناشناخته است.'],
  [/^batch_size must be/, 'batch_size', () => 'تعداد اجرای موازی باید ۱ یا ۲ باشد.'],
  [/^pass_if must be/, 'pass_if', () => 'شرط پاس باید ≤ یا ≥ باشد.'],
  [/^([a-z_0-9]+) must be boolean/, m => m[1], () => 'این گزینه باید روشن یا خاموش باشد.'],
  [/^([a-z_0-9]+): expected finite number in \[(.+), (.+)\]/, m => m[1], m => `${FIELDS[m[1]]?.label ?? m[1]}: عددی در بازه ${m[2]} تا ${m[3]} وارد کنید.`],
  [/^Expected a JSON object/, null, () => 'فایل پروژه باید یک شیء JSON باشد.'],
];

export function translateEngineError(text) {
  for (const [pattern, key, render] of ENGINE_ERRORS) {
    const match = pattern.exec(text);
    if (match) return { key: typeof key === 'function' ? key(match) : key, message: render(match) };
  }
  return { key: null, message: 'موتور این ورودی را نپذیرفت.' };
}
