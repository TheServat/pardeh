import { ref } from 'vue'

export type Locale = 'fa' | 'en'
const messages: Record<Locale, Record<string, string>> = {
  fa: {
    appName: 'پرده', library: 'کتابخانه', playlists: 'فهرست‌های پخش', settings: 'تنظیمات', jobs: 'کارها',
    pasteUrl: 'نشانی ویدیو یا فهرست پخش یوتیوب را وارد کنید…', download: 'دانلود', importFile: 'افزودن فایل',
    localPath: 'مسیر کامل فایل روی رایانه', search: 'جستجو…', allCategories: 'همه دسته‌ها', allTags: 'همه برچسب‌ها',
    empty: 'هنوز ویدیویی نیست. یک نشانی یوتیوب را بالا بچسبانید.', pending: 'در انتظار دانلود',
    categories: 'دسته‌ها', tags: 'برچسب‌ها', save: 'ذخیره', delete: 'حذف', cancel: 'لغو', retry: 'تلاش دوباره',
    clearFinished: 'پاک‌کردن تمام‌شده‌ها', noJobs: 'کاری وجود ندارد', persian: 'فارسی', english: 'انگلیسی',
    size: 'اندازه', position: 'ارتفاع', swapOrder: 'جابه‌جایی ترتیب', generateEn: 'ساخت زیرنویس انگلیسی',
    translateFa: 'ترجمه به فارسی', noSub: 'بدون زیرنویس', next: 'بعدی', prev: 'قبلی', autoplay: 'پخش خودکار',
    playlist: 'فهرست پخش', newPlaylist: 'فهرست جدید', addToPlaylist: 'افزودن به فهرست', name: 'نام',
    translateAll: 'ترجمهٔ همه به فارسی', generateAll: 'ساخت زیرنویس انگلیسی برای همه', exportSrt: 'خروجی SRT',
    kind_manual: 'دستی', kind_auto: 'خودکار', kind_generated: 'تولیدشده', kind_translated: 'ترجمه‌شده', kind_edited: 'ویرایش‌شده', kind_uploaded: 'بارگذاری‌شده',
    storagePath: 'مسیر ذخیره‌سازی', freeSpace: 'فضای آزاد', sttEngine: 'موتور تشخیص گفتار', sttModel: 'مدل', device: 'دستگاه',
    computeType: 'نوع محاسبه', provider: 'سرویس ترجمه', apiKey: 'کلید API', unofficial: 'غیررسمی و دارای محدودیت نرخ',
    subLangs: 'زبان‌های پیش‌فرض زیرنویس', maxHeight: 'بیشینهٔ کیفیت دانلود', updateDownloader: 'به‌روزرسانی دانلودکننده',
    language: 'زبان رابط', saved: 'ذخیره شد', error: 'خطا', ollamaUrl: 'نشانی Ollama', batch: 'اندازهٔ دستهٔ ترجمه',
    concurrent: 'دانلود همزمان', version: 'نسخه', keys: 'میان‌برها: فاصله پخش/توقف، ←/→ ۵ ثانیه، ↑/↓ صدا، F تمام‌صفحه، M بی‌صدا، C فارسی، E انگلیسی، N/P بعدی/قبلی',
    status_queued: 'در صف', status_running: 'در حال اجرا', status_done: 'انجام شد', status_failed: 'ناموفق', status_cancelled: 'لغو شد',
    kind_resolve: 'بررسی نشانی', kind_download: 'دانلود', kind_transcribe: 'ساخت زیرنویس', kind_translate: 'ترجمه',
    deleteConfirm: 'این مورد حذف شود؟', editMeta: 'ویرایش', notFound: 'پیدا نشد', loading: 'در حال بارگذاری…', secretSet: 'تنظیم شده',
    err_needs_cookies: 'یوتیوب از این شبکه تأیید «ربات نیستم» می‌خواهد. برای رفع آن، کوکی مرورگر را در تنظیمات متصل کنید.', err_timeout: 'یوتیوب به موقع پاسخ نداد؛ اتصال اینترنت را بررسی کنید.', fixInSettings: 'رفتن به تنظیمات',
    connectBrowser: 'اتصال مرورگر (کوکی)', pairingToken: 'توکن جفت‌سازی', copy: 'کپی', rotate: 'توکن جدید', cookiesStored: 'کوکی ذخیره شده', cookiesNone: 'کوکی‌ای ذخیره نشده', deleteCookies: 'حذف کوکی‌ها',
    cookieWarn: 'هشدار: این کوکی‌ها دسترسی به حساب گوگل را می‌دهند. حتماً از یک حساب گوگل دوم (جدا از حساب اصلی) استفاده کنید.',
    step1: 'در Chrome/Edge: صفحهٔ chrome://extensions را باز کنید، «حالت توسعه‌دهنده» را روشن کنید و «Load unpacked» را بزنید و پوشهٔ extension پروژه را انتخاب کنید (Firefox: about:debugging ← Load Temporary Add-on).',
    step2: 'روی آیکن افزونه کلیک کنید، توکن بالا را یک‌بار جای‌گذاری کنید و «Send YouTube cookies» را بزنید.', denoMissing: 'Deno نصب نیست (برای یوتیوب لازم است)',
    err_bad_response: 'پاسخ نامعتبر از سرور؛ احتمالاً نسخهٔ قدیمی برنامه در حال اجراست. سرور را دوباره راه‌اندازی کنید.',
    youtubeCookies: 'کوکی‌های یوتیوب', openYoutube: 'باز کردن youtube.com', wizard1: 'در همان مرورگری که با یک حساب گوگل دوم وارد یوتیوب شده‌اید، یوتیوب را باز کنید.',
    wizard2: 'یک افزونهٔ صادرکنندهٔ کوکی (مثلاً «Get cookies.txt LOCALLY») یا افزونهٔ همراه این برنامه را نصب کنید و کوکی‌های youtube.com را به صورت cookies.txt (قالب Netscape) صادر کنید.',
    wizard3: 'فایل را اینجا رها کنید یا متن آن را جای‌گذاری کنید. فقط کوکی‌های youtube.com و google.com نگه داشته می‌شوند.',
    dropHere: 'فایل cookies.txt را اینجا رها کنید یا انتخاب کنید', pasteCookies: 'یا متن cookies.txt را اینجا جای‌گذاری کنید', testNow: 'آزمایش اتصال',
    testOk: 'اتصال به یوتیوب موفق بود', retryFailed: 'تلاش دوباره برای کارهای ناموفق', tooLarge: 'فایل بیش از حد بزرگ است', setCookies: 'تنظیم کوکی',
    cookies: 'کوکی مرورگر (برای عبور از تأیید «ربات نیستم» یوتیوب)', keyHint: 'کلید فقط روی همین رایانه ذخیره می‌شود', ollamaDown: 'Ollama در دسترس نیست',
  },
  en: {
    appName: 'Pardeh', library: 'Library', playlists: 'Playlists', settings: 'Settings', jobs: 'Jobs',
    pasteUrl: 'Paste a YouTube video or playlist URL…', download: 'Download', importFile: 'Add file',
    localPath: 'Full path of a video file on this computer', search: 'Search…', allCategories: 'All categories', allTags: 'All tags',
    empty: 'No videos yet. Paste a YouTube URL above.', pending: 'Waiting for download',
    categories: 'Categories', tags: 'Tags', save: 'Save', delete: 'Delete', cancel: 'Cancel', retry: 'Retry',
    clearFinished: 'Clear finished', noJobs: 'No jobs', persian: 'Persian', english: 'English',
    size: 'Size', position: 'Height', swapOrder: 'Swap order', generateEn: 'Generate English subtitles',
    translateFa: 'Translate to Persian', noSub: 'No subtitles', next: 'Next', prev: 'Previous', autoplay: 'Autoplay',
    playlist: 'Playlist', newPlaylist: 'New playlist', addToPlaylist: 'Add to playlist', name: 'Name',
    translateAll: 'Translate all to Persian', generateAll: 'Generate English for all', exportSrt: 'Export SRT',
    kind_manual: 'manual', kind_auto: 'auto', kind_generated: 'generated', kind_translated: 'translated', kind_edited: 'edited', kind_uploaded: 'uploaded',
    storagePath: 'Storage path', freeSpace: 'Free space', sttEngine: 'Speech-to-text engine', sttModel: 'Model', device: 'Device',
    computeType: 'Compute type', provider: 'Translation provider', apiKey: 'API key', unofficial: 'unofficial, rate limited',
    subLangs: 'Default subtitle languages', maxHeight: 'Max download quality', updateDownloader: 'Update downloader',
    language: 'Interface language', saved: 'Saved', error: 'Error', ollamaUrl: 'Ollama URL', batch: 'Translation batch size',
    concurrent: 'Concurrent downloads', version: 'Version', keys: 'Shortcuts: Space play/pause, Left/Right 5s, Up/Down volume, F fullscreen, M mute, C Persian, E English, N/P next/previous',
    status_queued: 'queued', status_running: 'running', status_done: 'done', status_failed: 'failed', status_cancelled: 'cancelled',
    kind_resolve: 'Resolving URL', kind_download: 'Download', kind_transcribe: 'Generate subtitles', kind_translate: 'Translate',
    deleteConfirm: 'Delete this item?', editMeta: 'Edit', notFound: 'Not found', loading: 'Loading…', secretSet: 'set',
    err_needs_cookies: 'YouTube asks this network to confirm you are not a bot. Connect your browser cookies in Settings to fix it.', err_timeout: 'YouTube did not answer in time; check your internet connection.', fixInSettings: 'Open settings',
    connectBrowser: 'Connect browser (cookies)', pairingToken: 'Pairing token', copy: 'Copy', rotate: 'New token', cookiesStored: 'Cookies stored', cookiesNone: 'No cookies stored', deleteCookies: 'Delete cookies',
    cookieWarn: 'Warning: these cookies grant access to the Google account. Use a secondary Google account, not your main one.',
    step1: 'Chrome/Edge: open chrome://extensions, enable Developer mode, click "Load unpacked" and pick the project\'s extension folder (Firefox: about:debugging, Load Temporary Add-on).',
    step2: 'Click the extension icon, paste the token above once, then press "Send YouTube cookies".', denoMissing: 'Deno is not installed (needed for YouTube)',
    err_bad_response: 'Invalid response from the server; an older backend may be running. Restart it.',
    youtubeCookies: 'YouTube cookies', openYoutube: 'Open youtube.com', wizard1: 'In the browser where you are signed in to YouTube with a secondary Google account, open YouTube.',
    wizard2: 'Install a cookie exporter (for example "Get cookies.txt LOCALLY") or this project\'s companion extension and export youtube.com cookies as cookies.txt (Netscape format).',
    wizard3: 'Drop the file here or paste its text. Only youtube.com and google.com cookies are kept.',
    dropHere: 'Drop a cookies.txt file here or choose one', pasteCookies: 'or paste the cookies.txt text here', testNow: 'Test connection',
    testOk: 'YouTube connection works', retryFailed: 'Retry failed jobs', tooLarge: 'File is too large', setCookies: 'Set cookies',
    cookies: 'Browser cookies (to pass YouTube bot checks)', keyHint: 'The key is stored only on this computer', ollamaDown: 'Ollama is not reachable',
  },
}

const stored = (typeof localStorage !== 'undefined' && localStorage.getItem('pardeh.locale')) as Locale | null
export const locale = ref<Locale>(stored === 'en' ? 'en' : 'fa')

export function setLocale(l: Locale): void {
  locale.value = l
  localStorage.setItem('pardeh.locale', l)
  document.documentElement.lang = l
  document.documentElement.dir = l === 'fa' ? 'rtl' : 'ltr'
}

export const t = (key: string): string => messages[locale.value][key] ?? messages.en[key] ?? key
