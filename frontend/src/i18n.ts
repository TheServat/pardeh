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
    keyHint: 'کلید فقط روی همین رایانه ذخیره می‌شود', ollamaDown: 'Ollama در دسترس نیست',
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
    keyHint: 'The key is stored only on this computer', ollamaDown: 'Ollama is not reachable',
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
