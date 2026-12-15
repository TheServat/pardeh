import { dsEn, dsFa } from './i18nDesign'
import { ref } from 'vue'
import { uiEn, uiFa } from './i18nUi'
import { learningEn, learningFa } from './i18nLearning'
import { modelsEn, modelsFa } from './i18nModels'
import { localModelsEn, localModelsFa } from './i18nLocalModels'
import { mcpEn, mcpFa } from './i18nMcp'
import { translateEn, translateFa } from './i18nTranslate'
import { hubEn, hubFa } from './i18nHub'
import { systemEn, systemFa } from './i18nSystem'
import { downloaderEn, downloaderFa } from './i18nDownloader'
import { foldersEn, foldersFa } from './i18nFolders'
import { lanFa, lanEn } from './i18nLan'
import { extensionEn, extensionFa } from './i18nExtension'

export type Locale = 'fa' | 'en'
const messages: Record<Locale, Record<string, string>> = {
  fa: {
    set_subtitle: 'برنامه را مطابق سلیقه و سخت‌افزار خودتان تنظیم کنید.', set_general: 'عمومی', set_generalHint: 'زبان رابط و زیرنویس‌هایی که به‌طور پیش‌فرض گرفته می‌شوند.',
    set_library: 'کتابخانه و دانلود', set_libraryHint: 'محل ذخیرهٔ ویدیوها، کیفیت دانلود و تعداد دانلود هم‌زمان.',
    set_speechHint: 'تولید زیرنویس انگلیسی روی همین دستگاه، وقتی ویدیو زیرنویس ندارد.', set_aiHint: 'برای هر کار، سرویس و مدل هوش مصنوعی را جدا انتخاب کنید.',
    set_summaryHint: 'زبان و طول خلاصه‌ای که برای ویدیوها ساخته می‌شود.', set_devices: 'دستگاه‌ها و اشتراک', set_devicesHint: 'بررسی خودکار کانال‌ها و دسترسی از گوشی در همین شبکه.',
    set_system: 'سیستم', set_systemHint: 'ابزارهای دانلود و پردازش ویدیو.', set_unsaved: 'تغییرات ذخیره‌نشده دارید', set_discard: 'لغو تغییرات', set_disk: 'فضای آزاد',
    appName: 'پیشه‌یار', library: 'کتابخانه', playlists: 'فهرست‌های پخش', settings: 'تنظیمات', jobs: 'کارها',
    pasteUrl: 'نشانی ویدیو یا فهرست پخش یوتیوب را وارد کنید…', download: 'دانلود', importFile: 'افزودن فایل',
    localPath: 'مسیر کامل فایل روی رایانه', search: 'جستجو…', allCategories: 'همه دسته‌ها', allTags: 'همه برچسب‌ها',
    empty: 'با «افزودن ویدیو» یک نشانی یوتیوب بچسبانید یا فایلی از رایانه اضافه کنید.', pending: 'در انتظار دانلود',
    categories: 'دسته‌ها', tags: 'برچسب‌ها', save: 'ذخیره', delete: 'حذف', cancel: 'لغو', retry: 'تلاش دوباره',
    clearFinished: 'پاک‌کردن تمام‌شده‌ها', noJobs: 'کاری وجود ندارد', persian: 'فارسی', english: 'انگلیسی',
    size: 'اندازه', position: 'ارتفاع', swapOrder: 'جابه‌جایی ترتیب', generateEn: 'ساخت زیرنویس انگلیسی',
    translateFa: 'ترجمه به فارسی', noSub: 'بدون زیرنویس', next: 'بعدی', prev: 'قبلی', autoplay: 'پخش خودکار',
    playlist: 'فهرست پخش', newPlaylist: 'فهرست جدید', addToPlaylist: 'افزودن به فهرست', name: 'نام',
    translateAll: 'ترجمهٔ همه به فارسی', generateAll: 'ساخت زیرنویس انگلیسی برای همه', exportSrt: 'خروجی SRT',
    kind_manual: 'دستی', kind_auto: 'خودکار', kind_generated: 'تولیدشده', kind_translated: 'ترجمه‌شده', kind_edited: 'ویرایش‌شده', kind_uploaded: 'بارگذاری‌شده',
    storagePath: 'مسیر ذخیره‌سازی', freeSpace: 'فضای آزاد', sttEngine: 'موتور تشخیص گفتار', sttModel: 'مدل', device: 'دستگاه',
    computeType: 'نوع محاسبه', provider: 'سرویس ترجمه', apiKey: 'کلید API', unofficial: 'غیررسمی و دارای محدودیت نرخ',
    subLangs: 'زبان‌های پیش‌فرض زیرنویس', maxHeight: 'بیشینهٔ کیفیت دانلود', updateDownloader: 'به‌روزرسانی دانلودکننده', about: 'دربارهٔ برنامه', aboutText: 'ویدیوهایتان با زیرنویس دوزبانه، روی دستگاه خودتان.', lic_title: 'مجوزها', lic_text: 'پیشه‌یار نرم‌افزار آزاد است و تحت مجوز GNU GPL نسخهٔ ۳ یا بالاتر (GPL-3.0-or-later) منتشر می‌شود. کد کامل هر نسخه در مخزن عمومی در دسترس است؛ این نشانی همان پیشنهاد کد منبع مجوز GPL است. هاب (Hub) سرویس جدا و اختصاصی است و شامل این مجوز نمی‌شود.', lic_source: 'کد منبع', lic_gpl: 'متن مجوز GPL-3.0', lic_show: 'مجوز بخش‌های ثالث', lic_hide: 'پنهان‌کردن', lic_loading: 'در حال بارگذاری…', lic_failed: 'بارگذاری مجوزها ممکن نشد.', sourceCode: 'کد منبع در GitHub', releases: 'نسخه‌ها و دانلود',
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
    continueWatching: 'ادامهٔ تماشا', latest: 'تازه‌ترین', resume: 'ادامه', play: 'پخش', pause: 'توقف', addVideo: 'افزودن ویدیو', allVideos: 'همهٔ ویدیوها', results: 'نتایج', noResults: 'نتیجه‌ای پیدا نشد',
    emptyTitle: 'کتابخانه هنوز خالی است', noPlaylists: 'هنوز فهرستی ندارید', noPlaylistsHint: 'یک فهرست پخش یوتیوب را دانلود کنید یا خودتان فهرست بسازید.', videos: 'ویدیو', h: 'ساعت', min: 'دقیقه', playAll: 'پخش همه',
    close: 'بستن', pipTitle: 'تصویر در تصویر', theaterMode: 'حالت سینما', fullscreen: 'تمام‌صفحه', help: 'راهنما',
    sc_playPause: 'پخش / توقف', sc_seek5: '۵ ثانیه جلو/عقب', sc_seek10: '۱۰ ثانیه جلو/عقب', sc_volume: 'صدا', sc_fullscreen: 'تمام‌صفحه', sc_theaterMode: 'حالت سینما', sc_pip: 'تصویر در تصویر',
    sc_mute: 'بی‌صدا', sc_persian: 'زیرنویس فارسی', sc_english: 'زیرنویس انگلیسی', sc_nextPrev: 'بعدی / قبلی', sc_help: 'این راهنما',
    src_manual: 'زیرنویس دستی یوتیوب', 'src_youtube-auto': 'خودکار یوتیوب', 'src_youtube-mt': 'ترجمهٔ ماشینی یوتیوب', src_generated: 'ساخته‌شده با Whisper', src_translated: 'ترجمهٔ پیشه‌یار', src_edited: 'ویرایش‌شده', src_uploaded: 'بارگذاری‌شده',
    fetchSubsAgain: 'دریافت دوبارهٔ زیرنویس یوتیوب', regenWhisper: 'ساخت دوبارهٔ انگلیسی با Whisper', regenConfirm: 'زیرنویس انگلیسی موجود با نسخهٔ Whisper جایگزین شود؟', persianTrack: 'زیرنویس فارسی', subTracks: 'زیرنویس‌های موجود',
    stage_queued: 'در صف', stage_extracting: 'آماده‌سازی صدا', stage_transcribing: 'تشخیص گفتار', stage_translating: 'ترجمه، دستهٔ', stage_downloading: 'دانلود', stage_contacting: 'ارتباط با یوتیوب', stage_working: 'در حال انجام', stage_playlist: 'در حال پردازش', done: 'انجام شد', downloading: 'دانلود',
    err_network: 'ارتباط با برنامه برقرار نشد. مطمئن شوید پیشه‌یار در حال اجراست.', err_space: 'فضای دیسک کافی نیست.', err_rate: 'درخواست‌ها زیاد بود؛ کمی صبر کنید و دوباره تلاش کنید.', err_server: 'خطایی در برنامه رخ داد.', err_generic: 'کاری که خواستید انجام نشد.', details: 'جزئیات',
    queued: 'به صف اضافه شد', subtitles: 'زیرنویس‌ها', organize: 'دسته‌بندی', addCategory: 'افزودن دسته…', addTag: 'افزودن برچسب…', deleteVideo: 'حذف این ویدیو', upNext: 'بعدی در فهرست', localFile: 'فایل محلی',
    stage_loadingModel: 'بارگذاری مدل', stage_sentences: 'ترجمهٔ جمله', src_recovered: 'بازیابی‌شده', testTranslation: 'آزمایش ترجمه', numCtx: 'اندازهٔ زمینهٔ Ollama', polish: 'پرداخت نهایی با مدل زبانی (اختیاری)', polishProvider: 'مدل پرداخت',
    slowHint: 'روی این کارت گرافیک کند است؛ ترجمهٔ رایگان گوگل یا OpenRouter را امتحان کنید.', fastDefault: 'گوگل رایگان (سریع)', rescan: 'اسکن دوبارهٔ پوشهٔ رسانه', seconds: 'ثانیه', tps: 'توکن بر ثانیه',
    err_google_unavailable: 'گوگل در دسترس نیست یا محدودیت نرخ اعمال کرده؛ کمی بعد دوباره تلاش کنید.', err_ollama_model_missing: 'مدل Ollama نصب نیست.',
    youtubeCookies: 'کوکی‌های یوتیوب', openYoutube: 'باز کردن youtube.com', wizard1: 'در همان مرورگری که با یک حساب گوگل دوم وارد یوتیوب شده‌اید، یوتیوب را باز کنید.',
    wizard2: 'ساده‌ترین راه: افزونهٔ پیشه‌یار را در بخش «اتصال مرورگر» پایین همین کارت نصب کنید. یا با یک افزونهٔ صادرکنندهٔ کوکی (مثلاً «Get cookies.txt LOCALLY») کوکی‌های youtube.com را به صورت cookies.txt (قالب Netscape) صادر کنید.',
    wizard3: 'فایل را اینجا رها کنید یا متن آن را جای‌گذاری کنید. فقط کوکی‌های youtube.com و google.com نگه داشته می‌شوند.',
    dropHere: 'فایل cookies.txt را اینجا رها کنید یا انتخاب کنید', pasteCookies: 'یا متن cookies.txt را اینجا جای‌گذاری کنید', testNow: 'آزمایش اتصال',
    testOk: 'اتصال به یوتیوب موفق بود', retryFailed: 'تلاش دوباره برای کارهای ناموفق', tooLarge: 'فایل بیش از حد بزرگ است', setCookies: 'تنظیم کوکی',
    cookies: 'کوکی مرورگر (برای عبور از تأیید «ربات نیستم» یوتیوب)', keyHint: 'کلید فقط روی همین رایانه ذخیره می‌شود', ollamaDown: 'Ollama در دسترس نیست',
    summary: 'خلاصه', chapters: 'فصل‌ها', insights: 'خلاصه و فصل‌ها', searchPage: 'جستجو در زیرنویس‌ها', subscriptions: 'اشتراک‌ها',
    sumGenerate: 'ساخت خلاصه', sumRegenerate: 'ساخت دوبارهٔ خلاصه', sumCopy: 'کپی متن', sumCopied: 'متن خلاصه کپی شد', sumDownload: 'دریافت .md', sumStale: 'زیرنویس از زمان ساخت این خلاصه تغییر کرده است.',
    sumNone: 'هنوز خلاصه‌ای برای این ویدیو ساخته نشده است.', sumProvider: 'سرویس', sumLang: 'زبان خلاصه', sumLength: 'اندازه', lenShort: 'کوتاه', lenDetailed: 'مفصل', sumDelete: 'حذف خلاصه', sumBy: 'ساخته‌شده با',
    sumDone: 'خلاصه آماده شد', kind_summarize: 'خلاصه‌سازی', kind_chapters: 'ساخت فصل‌ها', kind_subcheck: 'بررسی اشتراک',
    err_llm_missing_key: 'کلید API این سرویس تنظیم نشده است. آن را در تنظیمات وارد کنید.', err_llm_unreachable: 'به سرویس مدل زبانی وصل نشد. اگر از Ollama استفاده می‌کنید مطمئن شوید روشن است.',
    err_llm_timeout: 'مدل زبانی به موقع پاسخ نداد؛ دوباره تلاش کنید یا مدل سبک‌تری انتخاب کنید.', err_llm_model_missing: 'مدل انتخاب‌شده در دسترس نیست. نام مدل را در تنظیمات بررسی کنید.',
    err_llm_rate_limited: 'سرویس مدل زبانی محدودیت نرخ اعمال کرد؛ کمی بعد دوباره تلاش کنید.', err_llm_bad_response: 'پاسخ مدل زبانی قابل استفاده نبود؛ دوباره تلاش کنید.', err_llm_error: 'خطایی در سرویس مدل زبانی رخ داد.',
    err_no_transcript: 'این ویدیو هنوز زیرنویسی ندارد؛ ابتدا زیرنویس بسازید.', err_lan_token: 'دسترسی ممنوع است. کد QR را از بخش تنظیمات روی رایانهٔ اصلی اسکن کنید.',
    chaptersNone: 'برای این ویدیو فصلی ثبت نشده است.', chaptersGenerate: 'ساخت فصل‌ها با مدل زبانی', chaptersRegenerate: 'ساخت دوبارهٔ فصل‌ها', chSrc_youtube: 'از یوتیوب', chSrc_llm: 'ساخته‌شده با مدل زبانی', chaptersDone: 'فصل‌ها آماده شد',
    searchPlaceholder: 'عبارتی را در همهٔ زیرنویس‌ها جستجو کنید…', searchHint: 'حداقل دو حرف بنویسید.', searchIndexing: 'فهرست جستجو در حال ساخت است؛ نتایج ممکن است ناقص باشند.', searchNone: 'در زیرنویس‌ها چیزی پیدا نشد.', searchMore: 'مورد دیگر', anyLang: 'همهٔ زبان‌ها', searching: 'در حال جستجو…',
    subNew: 'دنبال کردن کانال یا فهرست پخش', subUrl: 'نشانی کانال یا فهرست پخش یوتیوب', subFollow: 'دنبال کردن', subAutoSubs: 'زیرنویس خودکار', subTranslate: 'ترجمه به فارسی', subBackfill: 'دانلود چند ویدیوی آخر', subPause: 'توقف', subResume: 'ادامه', subCheck: 'بررسی اکنون',
    subLast: 'آخرین بررسی', subNever: 'هنوز بررسی نشده', subNext: 'بررسی بعدی', subIntervalNote: 'فاصلهٔ بررسی در تنظیمات تعیین می‌شود (پیش‌فرض ۶ ساعت).', subEmpty: 'هنوز کانال یا فهرستی را دنبال نمی‌کنید.', subPaused: 'متوقف', subChannel: 'کانال', subPlaylist: 'فهرست پخش', subDeleteConfirm: 'این اشتراک حذف شود؟ ویدیوهای دانلودشده می‌مانند.', subAdded: 'اشتراک اضافه شد',
    subErrCookies: 'یوتیوب تأیید «ربات نیستم» می‌خواهد؛ بررسی‌ها تا رفع آن با فاصلهٔ بیشتر تکرار می‌شود.', subErrOther: 'آخرین بررسی ناموفق بود',
    summarySettings: 'خلاصه‌سازی', sumOllamaModel: 'مدل Ollama برای خلاصه', sumModelHint: 'مدل‌های فقط‌ترجمه (مثل translategemma) برای خلاصه ضعیف‌اند؛ یک مدل عمومی انتخاب کنید. خالی = همان مدل ترجمه.',
    subSettings: 'اشتراک‌ها', subHours: 'فاصلهٔ بررسی (ساعت)',
    lanTitle: 'دسترسی از شبکهٔ محلی (موبایل)', lanEnable: 'اجازهٔ دسترسی از شبکهٔ محلی', lanHint: 'پس از فعال‌سازی، ذخیره و راه‌اندازی دوبارهٔ پیشه‌یار، کد QR را با گوشی اسکن کنید. هر درخواست از دستگاه دیگر نیاز به توکن دارد.',
    lanRestart: 'برای اعمال تغییر، پیشه‌یار را دوباره راه‌اندازی کنید.', lanRotate: 'توکن جدید (قطع دسترسی دستگاه‌ها)', lanLink: 'پیوند اتصال', lanAddresses: 'نشانی‌ها', lanOff: 'دسترسی شبکهٔ محلی خاموش است.', lanQr: 'کد QR اتصال',
    pwaNote: 'برای نصب به‌صورت برنامه، به آدرس localhost یا HTTPS نیاز است.',
  },
  en: {
    set_subtitle: 'Tune Pisheyar to your taste and your hardware.', set_general: 'General', set_generalHint: 'Interface language and the subtitles fetched by default.',
    set_library: 'Library and downloads', set_libraryHint: 'Where videos are stored, download quality and parallel downloads.',
    set_speechHint: 'Generates English subtitles on this device when a video has none.', set_aiHint: 'Pick the AI service and model separately for each task.',
    set_summaryHint: 'Language and length of the summaries made for videos.', set_devices: 'Devices and subscriptions', set_devicesHint: 'Automatic channel checks and access from a phone on this network.',
    set_system: 'System', set_systemHint: 'The download and video processing tools.', set_unsaved: 'You have unsaved changes', set_discard: 'Discard', set_disk: 'Free space',
    appName: 'Pisheyar', library: 'Library', playlists: 'Playlists', settings: 'Settings', jobs: 'Jobs',
    pasteUrl: 'Paste a YouTube video or playlist URL…', download: 'Download', importFile: 'Add file',
    localPath: 'Full path of a video file on this computer', search: 'Search…', allCategories: 'All categories', allTags: 'All tags',
    empty: 'Use “Add video” to paste a YouTube link or import a file from this computer.', pending: 'Waiting for download',
    categories: 'Categories', tags: 'Tags', save: 'Save', delete: 'Delete', cancel: 'Cancel', retry: 'Retry',
    clearFinished: 'Clear finished', noJobs: 'No jobs', persian: 'Persian', english: 'English',
    size: 'Size', position: 'Height', swapOrder: 'Swap order', generateEn: 'Generate English subtitles',
    translateFa: 'Translate to Persian', noSub: 'No subtitles', next: 'Next', prev: 'Previous', autoplay: 'Autoplay',
    playlist: 'Playlist', newPlaylist: 'New playlist', addToPlaylist: 'Add to playlist', name: 'Name',
    translateAll: 'Translate all to Persian', generateAll: 'Generate English for all', exportSrt: 'Export SRT',
    kind_manual: 'manual', kind_auto: 'auto', kind_generated: 'generated', kind_translated: 'translated', kind_edited: 'edited', kind_uploaded: 'uploaded',
    storagePath: 'Storage path', freeSpace: 'Free space', sttEngine: 'Speech-to-text engine', sttModel: 'Model', device: 'Device',
    computeType: 'Compute type', provider: 'Translation provider', apiKey: 'API key', unofficial: 'unofficial, rate limited',
    subLangs: 'Default subtitle languages', maxHeight: 'Max download quality', updateDownloader: 'Update downloader', about: 'About', aboutText: 'Your videos with bilingual subtitles, on your own device.', lic_title: 'Licences', lic_text: 'Pisheyar is free software under the GNU General Public License, version 3 or later (GPL-3.0-or-later). The complete source of every release is in the public repository; that address is also the written source offer the GPL requires. The Hub is a separate proprietary service and is not covered by this licence.', lic_source: 'Source code', lic_gpl: 'GPL-3.0 text', lic_show: 'Third-party licences', lic_hide: 'Hide', lic_loading: 'Loading…', lic_failed: 'Could not load the licences.', sourceCode: 'Source code on GitHub', releases: 'Releases and downloads',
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
    continueWatching: 'Continue watching', latest: 'Latest', resume: 'Resume', play: 'Play', pause: 'Pause', addVideo: 'Add video', allVideos: 'All videos', results: 'Results', noResults: 'No matches',
    emptyTitle: 'Your library is empty', noPlaylists: 'No playlists yet', noPlaylistsHint: 'Download a YouTube playlist or create your own.', videos: 'videos', h: 'h', min: 'min', playAll: 'Play all',
    close: 'Close', pipTitle: 'Picture in picture', theaterMode: 'Theater mode', fullscreen: 'Fullscreen', help: 'Help',
    sc_playPause: 'Play / pause', sc_seek5: 'Seek 5 s', sc_seek10: 'Seek 10 s', sc_volume: 'Volume', sc_fullscreen: 'Fullscreen', sc_theaterMode: 'Theater mode', sc_pip: 'Picture in picture',
    sc_mute: 'Mute', sc_persian: 'Persian subtitles', sc_english: 'English subtitles', sc_nextPrev: 'Next / previous', sc_help: 'This help',
    src_manual: 'YouTube manual', 'src_youtube-auto': 'YouTube auto-captions', 'src_youtube-mt': 'YouTube machine translation', src_generated: 'Whisper', src_translated: 'Pisheyar translation', src_edited: 'edited', src_uploaded: 'uploaded',
    fetchSubsAgain: 'Fetch YouTube subtitles again', regenWhisper: 'Regenerate English with Whisper', regenConfirm: 'Replace the existing English subtitles with a Whisper version?', persianTrack: 'Persian track', subTracks: 'Available tracks',
    stage_queued: 'Queued', stage_extracting: 'Preparing audio', stage_transcribing: 'Transcribing', stage_translating: 'Translating batch', stage_downloading: 'Downloading', stage_contacting: 'Contacting YouTube', stage_working: 'Working', stage_playlist: 'Processing', done: 'Done', downloading: 'Downloads',
    err_network: 'Could not reach the app. Make sure Pisheyar is running.', err_space: 'Not enough disk space.', err_rate: 'Too many requests; wait a moment and try again.', err_server: 'Something went wrong in the app.', err_generic: 'That did not work.', details: 'Details',
    queued: 'Added to the queue', subtitles: 'Subtitles', organize: 'Organize', addCategory: 'Add category…', addTag: 'Add tag…', deleteVideo: 'Delete this video', upNext: 'Up next', localFile: 'Local file',
    stage_loadingModel: 'Loading model', stage_sentences: 'Translating sentence', src_recovered: 'recovered', testTranslation: 'Test translation', numCtx: 'Ollama context size', polish: 'Polish with an LLM (optional)', polishProvider: 'Polish model',
    slowHint: 'Slow on this GPU: try free Google or OpenRouter instead.', fastDefault: 'Google free (fast)', rescan: 'Rescan media folder', seconds: 's', tps: 'tokens/s',
    err_google_unavailable: 'Google is unavailable or rate limiting; try again shortly.', err_ollama_model_missing: 'The Ollama model is not installed.',
    youtubeCookies: 'YouTube cookies', openYoutube: 'Open youtube.com', wizard1: 'In the browser where you are signed in to YouTube with a secondary Google account, open YouTube.',
    wizard2: 'Easiest: install the Pisheyar extension in the "Connect your browser" part below. Or export youtube.com cookies as cookies.txt (Netscape format) with a cookie exporter such as "Get cookies.txt LOCALLY".',
    wizard3: 'Drop the file here or paste its text. Only youtube.com and google.com cookies are kept.',
    dropHere: 'Drop a cookies.txt file here or choose one', pasteCookies: 'or paste the cookies.txt text here', testNow: 'Test connection',
    testOk: 'YouTube connection works', retryFailed: 'Retry failed jobs', tooLarge: 'File is too large', setCookies: 'Set cookies',
    cookies: 'Browser cookies (to pass YouTube bot checks)', keyHint: 'The key is stored only on this computer', ollamaDown: 'Ollama is not reachable',
    summary: 'Summary', chapters: 'Chapters', insights: 'Summary and chapters', searchPage: 'Search subtitles', subscriptions: 'Subscriptions',
    sumGenerate: 'Generate summary', sumRegenerate: 'Regenerate summary', sumCopy: 'Copy text', sumCopied: 'Summary copied', sumDownload: 'Download .md', sumStale: 'The subtitles changed since this summary was made.',
    sumNone: 'No summary has been generated for this video yet.', sumProvider: 'Provider', sumLang: 'Summary language', sumLength: 'Length', lenShort: 'Short', lenDetailed: 'Detailed', sumDelete: 'Delete summary', sumBy: 'Generated with',
    sumDone: 'Summary is ready', kind_summarize: 'Summarize', kind_chapters: 'Generate chapters', kind_subcheck: 'Subscription check',
    err_llm_missing_key: 'The API key for this provider is not set. Add it in Settings.', err_llm_unreachable: 'Could not reach the language model service. If you use Ollama, make sure it is running.',
    err_llm_timeout: 'The language model did not answer in time; try again or pick a lighter model.', err_llm_model_missing: 'The selected model is not available. Check the model name in Settings.',
    err_llm_rate_limited: 'The language model service is rate limiting; try again shortly.', err_llm_bad_response: 'The model reply was not usable; try again.', err_llm_error: 'The language model service reported an error.',
    err_no_transcript: 'This video has no subtitles yet; generate subtitles first.', err_lan_token: 'Access denied. Scan the QR code from Settings on the main computer.',
    chaptersNone: 'No chapters for this video.', chaptersGenerate: 'Generate chapters with an LLM', chaptersRegenerate: 'Regenerate chapters', chSrc_youtube: 'from YouTube', chSrc_llm: 'LLM generated', chaptersDone: 'Chapters are ready',
    searchPlaceholder: 'Search all subtitles for a phrase…', searchHint: 'Type at least two characters.', searchIndexing: 'The search index is still being built; results may be incomplete.', searchNone: 'Nothing found in the subtitles.', searchMore: 'more', anyLang: 'All languages', searching: 'Searching…',
    subNew: 'Follow a channel or playlist', subUrl: 'YouTube channel or playlist URL', subFollow: 'Follow', subAutoSubs: 'Automatic subtitles', subTranslate: 'Translate to Persian', subBackfill: 'Download the latest N videos', subPause: 'Pause', subResume: 'Resume', subCheck: 'Check now',
    subLast: 'Last checked', subNever: 'Not checked yet', subNext: 'Next check', subIntervalNote: 'The check interval is set in Settings (default 6 hours).', subEmpty: 'You are not following any channel or playlist yet.', subPaused: 'Paused', subChannel: 'Channel', subPlaylist: 'Playlist', subDeleteConfirm: 'Delete this subscription? Downloaded videos stay.', subAdded: 'Subscription added',
    subErrCookies: 'YouTube asks to confirm you are not a bot; checks are repeated less often until this is fixed.', subErrOther: 'The last check failed',
    summarySettings: 'Summaries', sumOllamaModel: 'Ollama model for summaries', sumModelHint: 'Translation-only models (such as translategemma) summarise poorly; pick a general model. Empty = the translation model.',
    subSettings: 'Subscriptions', subHours: 'Check interval (hours)',
    lanTitle: 'Local network access (phone)', lanEnable: 'Allow access from the local network', lanHint: 'After enabling, save and restart Pisheyar, then scan the QR code with your phone. Every request from another device needs the token.',
    lanRestart: 'Restart Pisheyar to apply the change.', lanRotate: 'New token (signs out devices)', lanLink: 'Connection link', lanAddresses: 'Addresses', lanOff: 'Local network access is off.', lanQr: 'Connection QR code',
    pwaNote: 'Installing as an app needs localhost or HTTPS.',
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

Object.assign(messages.fa, learningFa)  // language-learning strings live in i18nLearning.ts
Object.assign(messages.en, learningEn)
Object.assign(messages.fa, modelsFa)  // per-task model picker strings live in i18nModels.ts
Object.assign(messages.en, modelsEn)
Object.assign(messages.fa, localModelsFa)  // local model manager strings live in i18nLocalModels.ts
Object.assign(messages.en, localModelsEn)
Object.assign(messages.fa, translateFa)  // translation settings and glossary strings live in i18nTranslate.ts
Object.assign(messages.en, translateEn)
Object.assign(messages.fa, hubFa)  // Pisheyar Hub account, sharing and community strings live in i18nHub.ts
Object.assign(messages.en, hubEn)
Object.assign(messages.fa, systemFa)  // update and pronunciation strings live in i18nSystem.ts
Object.assign(messages.en, systemEn)
Object.assign(messages.fa, downloaderFa)  // downloader (yt-dlp) update strings live in i18nDownloader.ts
Object.assign(messages.en, downloaderEn)
Object.assign(messages.fa, mcpFa)  // Agents (MCP) strings live in i18nMcp.ts
Object.assign(messages.en, mcpEn)
Object.assign(messages.fa, foldersFa)  // library folder list strings live in i18nFolders.ts
Object.assign(messages.en, foldersEn)
Object.assign(messages.fa, lanFa)  // local network port, phone and firewall strings live in i18nLan.ts
Object.assign(messages.en, lanEn)
Object.assign(messages.fa, extensionFa)  // browser extension section strings live in i18nExtension.ts
Object.assign(messages.en, extensionEn)

export const t = (key: string): string => messages[locale.value][key] ?? messages.en[key] ?? key

Object.assign(messages.fa, dsFa)  // redesign strings (player menus, background setting) live in i18nDesign.ts
Object.assign(messages.en, dsEn)
Object.assign(messages.fa, uiFa)  // shell, theme and selection strings live in i18nUi.ts
Object.assign(messages.en, uiEn)
