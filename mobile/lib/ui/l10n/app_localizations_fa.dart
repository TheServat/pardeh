// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Persian (`fa`).
class L10nFa extends L10n {
  L10nFa([String locale = 'fa']) : super(locale);

  @override
  String get appName => 'Pisheyar';

  @override
  String get signInTitle => 'ویدیوهای شما، زیرنویس‌های شما';

  @override
  String get signInSubtitle =>
      'با حساب پیشه‌یار وارد شوید تا ویدیوهایی را که در برنامهٔ رایانه زیرنویس کرده‌اید ببینید.';

  @override
  String get signInButton => 'ورود با حساب پیشه‌یار';

  @override
  String get signInGoogleHint =>
      'ورود با گوگل، تلگرام و بله هم در صفحهٔ ورود هست.';

  @override
  String get signInWaitingTitle => 'تأیید این دستگاه';

  @override
  String get signInInstructions =>
      'صفحه‌ای در مرورگر باز شد. همان‌جا وارد شوید (با ایمیل، گوگل، تلگرام یا بله) و کد زیر را تأیید کنید. اگر باز نشد، دکمه را بزنید و کد را وارد کنید.';

  @override
  String get signInCodeLabel => 'کد شما';

  @override
  String get signInOpenBrowser => 'باز کردن صفحهٔ ورود';

  @override
  String get signInCancel => 'لغو';

  @override
  String get signInDenied => 'درخواست در مرورگر رد شد.';

  @override
  String get signInExpired => 'کد منقضی شد. دوباره شروع کنید.';

  @override
  String get signInFailed =>
      'ورود کامل نشد. اتصال را بررسی کنید و دوباره تلاش کنید.';

  @override
  String get myVideos => 'ویدیوهای من';

  @override
  String get emptyTitle => 'هنوز ویدیویی نیست';

  @override
  String get emptyBody =>
      'در برنامهٔ رایانهٔ پیشه‌یار برای یک ویدیوی یوتیوب زیرنویس بسازید و با همین حساب وارد شوید. ویدیو اینجا نمایش داده می‌شود.';

  @override
  String get offlineBanner =>
      'آفلاین هستید. ویدیوهای ذخیره‌شده نمایش داده می‌شوند.';

  @override
  String get offlineEmpty =>
      'آفلاین هستید و هنوز چیزی ذخیره نشده است. یک بار به اینترنت وصل شوید تا ویدیوها بارگیری شوند.';

  @override
  String get errorTitle => 'مشکلی پیش آمد';

  @override
  String get retry => 'تلاش دوباره';

  @override
  String percentValue(int n) {
    final intl.NumberFormat nNumberFormat = intl.NumberFormat.decimalPattern(
      localeName,
    );
    final String nString = nNumberFormat.format(n);

    return '$nString٪';
  }

  @override
  String progressPercent(int percent) {
    final intl.NumberFormat percentNumberFormat =
        intl.NumberFormat.decimalPattern(localeName);
    final String percentString = percentNumberFormat.format(percent);

    return '$percentString٪ دیده شده';
  }

  @override
  String durationHm(int hours, int minutes) {
    final intl.NumberFormat hoursNumberFormat =
        intl.NumberFormat.decimalPattern(localeName);
    final String hoursString = hoursNumberFormat.format(hours);
    final intl.NumberFormat minutesNumberFormat =
        intl.NumberFormat.decimalPattern(localeName);
    final String minutesString = minutesNumberFormat.format(minutes);

    return '$hoursString ساعت و $minutesString دقیقه';
  }

  @override
  String durationMin(int minutes) {
    final intl.NumberFormat minutesNumberFormat =
        intl.NumberFormat.decimalPattern(localeName);
    final String minutesString = minutesNumberFormat.format(minutes);

    return '$minutesString دقیقه';
  }

  @override
  String videoSemantics(Object title, Object duration, Object progress) {
    return '$title، $duration، $progress';
  }

  @override
  String get subtitlesDual => 'انگلیسی و فارسی';

  @override
  String get subtitlesEn => 'انگلیسی';

  @override
  String get subtitlesFa => 'فارسی';

  @override
  String get subtitlesOff => 'خاموش';

  @override
  String get subtitleSettings => 'تنظیمات زیرنویس';

  @override
  String get subtitleMode => 'زیرنویس';

  @override
  String get textSize => 'اندازهٔ متن';

  @override
  String get subtitlePosition => 'جایگاه';

  @override
  String get positionLow => 'پایین';

  @override
  String get positionHigh => 'بالا';

  @override
  String get fullscreen => 'تمام‌صفحه';

  @override
  String get exitFullscreen => 'خروج از تمام‌صفحه';

  @override
  String get communitySubtitles => 'زیرنویس جامعه';

  @override
  String get communityBody =>
      'زیرنویس‌هایی که دیگران برای این ویدیو به اشتراک گذاشته‌اند.';

  @override
  String get communityEmpty => 'برای این ویدیو زیرنویس جامعه‌ای نیست.';

  @override
  String get communityUse => 'استفاده از این زیرنویس';

  @override
  String get ownSubtitles => 'زیرنویس‌های من';

  @override
  String get noSubtitles => 'هنوز زیرنویسی برای این ویدیو نیست.';

  @override
  String get subtitlesLoading => 'در حال بارگیری زیرنویس';

  @override
  String get subtitlesFailed => 'زیرنویس بارگیری نشد.';

  @override
  String get subtitlesFromCommunity => 'زیرنویس جامعه';

  @override
  String get wordCardTitle => 'واژه';

  @override
  String get wordCardTranslation => 'ترجمهٔ همین خط';

  @override
  String get wordCardNone => 'برای این خط ترجمه‌ای نیست.';

  @override
  String get close => 'بستن';

  @override
  String get playerUnavailable => 'این ویدیو در برنامه پخش نمی‌شود.';

  @override
  String get openInYouTube => 'باز کردن در یوتیوب';

  @override
  String get back => 'بازگشت';

  @override
  String get settings => 'تنظیمات';

  @override
  String get language => 'زبان';

  @override
  String get persian => 'فارسی';

  @override
  String get english => 'English';

  @override
  String get theme => 'پوسته';

  @override
  String get themeSystem => 'سیستم';

  @override
  String get themeLight => 'روشن';

  @override
  String get themeDark => 'تیره';

  @override
  String get signOut => 'خروج';

  @override
  String get signOutConfirm =>
      'از این دستگاه خارج می‌شوید؟ ویدیوهای ذخیره‌شده روی گوشی می‌مانند.';

  @override
  String get cancel => 'انصراف';

  @override
  String get about => 'دربارهٔ برنامه';

  @override
  String versionLabel(Object version) {
    return 'نسخهٔ $version';
  }

  @override
  String signedInAs(Object name) {
    return 'واردشده با نام $name';
  }

  @override
  String get errNetwork => 'اتصال به سرور پیشه‌یار برقرار نشد.';

  @override
  String get errTimeout => 'سرور دیر پاسخ داد.';

  @override
  String get errServer => 'سرور مشکل دارد. بعداً دوباره تلاش کنید.';

  @override
  String get errRateLimited => 'درخواست‌ها زیاد است. کمی صبر کنید.';

  @override
  String get errInvalid => 'سرور داده‌ای فرستاد که برنامه نتوانست بخواند.';

  @override
  String get errTooLarge => 'فایل زیرنویس بیش از حد بزرگ است.';

  @override
  String get errNotFound => 'پیدا نشد.';

  @override
  String get errUnknown => 'خطای غیرمنتظره.';

  @override
  String get play => 'پخش';

  @override
  String get pause => 'توقف';

  @override
  String get seekBack10 => '۱۰ ثانیه عقب';

  @override
  String get seekForward10 => '۱۰ ثانیه جلو';

  @override
  String get loopLine => 'تکرار این خط';

  @override
  String get stopLoop => 'توقف تکرار';

  @override
  String get loopOn => 'این خط تکرار می‌شود';

  @override
  String get transcript => 'متن کامل';

  @override
  String get transcriptEmpty => 'برای این ویدیو متنی نیست.';

  @override
  String get subtitleStyle => 'سبک';

  @override
  String get styleBox => 'کادر';

  @override
  String get styleShadow => 'سایه';

  @override
  String get previousLine => 'خط قبلی';

  @override
  String get nextLine => 'خط بعدی';

  @override
  String get videoPosition => 'جایگاه ویدیو';

  @override
  String get settingsHint =>
      'زیرنویس را به چپ یا راست بکشید تا بین خط‌ها بپرید. روی ویدیو دو بار بزنید تا ۱۰ ثانیه جابه‌جا شود.';

  @override
  String get signInScanHint =>
      'با گوشی اسکن کنید، آنجا وارد شوید و این تلویزیون را تأیید کنید. یا pisheyar.com/device را باز کنید و کد را بنویسید.';

  @override
  String get modeDualShort => 'EN + فا';

  @override
  String get styleSoft => 'ملایم';

  @override
  String get unlockControls => 'باز کردن قفل کنترل‌ها';

  @override
  String get lockControls => 'قفل کنترل‌ها';

  @override
  String get playerTools => 'بیشتر';

  @override
  String get playbackSpeed => 'سرعت';

  @override
  String get abSetA => 'تکرار الف-ب: نقطهٔ الف';

  @override
  String get abSetB => 'تکرار الف-ب: نقطهٔ ب';

  @override
  String get abClear => 'پاک‌کردن تکرار الف-ب';

  @override
  String get transcriptNow => 'اکنون';

  @override
  String get searchVideos => 'جست‌وجو در ویدیوهای من';

  @override
  String get filterAll => 'همه';

  @override
  String get filterInProgress => 'در حال تماشا';

  @override
  String get filterWatched => 'دیده‌شده';

  @override
  String get openGuide => 'چطور اولین ویدیوها را بسازم؟';

  @override
  String get replayIntro => 'نمایش دوبارهٔ معرفی';

  @override
  String get replayIntroBody =>
      'پنج صفحهٔ کوتاه دربارهٔ کار پیشه‌یار و شروع کار.';

  @override
  String get noMatches => 'چیزی پیدا نشد';

  @override
  String get noMatchesBody => 'واژهٔ دیگری امتحان کنید یا فیلترها را بردارید.';

  @override
  String get continueWatching => 'ادامهٔ تماشا';

  @override
  String timeLeft(Object time) {
    return '$time مانده';
  }

  @override
  String get guideTitle => 'راهنما';

  @override
  String get searchGuide => 'جست‌وجو در راهنما';

  @override
  String get skip => 'رد کردن';

  @override
  String get next => 'بعدی';

  @override
  String get getStarted => 'شروع';

  @override
  String get howItWorks => 'پیشه‌یار چگونه کار می‌کند؟';

  @override
  String get appearance => 'ظاهر';

  @override
  String get account => 'حساب';

  @override
  String get help => 'راهنما';

  @override
  String get guideHint =>
      'پیشه‌یار چیست، ساخت زیرنویس، ورود، پخش‌کننده و رفع مشکل.';

  @override
  String get subtitleSettingsHint => 'حالت، سبک، اندازه و جایگاه زیرنویس.';

  @override
  String get community => 'جامعه';

  @override
  String get learn => 'یادگیری';

  @override
  String get searchCommunity => 'جست‌وجو در زیرنویس‌های اشتراکی';

  @override
  String get tabForYou => 'برای شما';

  @override
  String get tabLatest => 'تازه‌ترین';

  @override
  String get tabTop => 'برترین';

  @override
  String get tabFollowing => 'دنبال‌شده‌ها';

  @override
  String get followingEmpty => 'هنوز کسی را دنبال نکرده‌اید';

  @override
  String get followingEmptyBody =>
      'سازندگان را دنبال کنید تا زیرنویس‌های تازه‌شان اینجا بیاید.';

  @override
  String get topContributors => 'برترین سازندگان';

  @override
  String get communityMember => 'عضو پیشه‌یار';

  @override
  String get openPost => 'باز کردن';

  @override
  String get star => 'ستاره';

  @override
  String get comments => 'نظرها';

  @override
  String get save => 'ذخیره';

  @override
  String get share => 'هم‌رسانی';

  @override
  String get actionFailed =>
      'انجام نشد. اتصال را بررسی کنید و دوباره تلاش کنید.';

  @override
  String get timeNow => 'اکنون';

  @override
  String timeMinutes(int n) {
    final intl.NumberFormat nNumberFormat = intl.NumberFormat.decimalPattern(
      localeName,
    );
    final String nString = nNumberFormat.format(n);

    return '$nString دقیقه پیش';
  }

  @override
  String timeHours(int n) {
    final intl.NumberFormat nNumberFormat = intl.NumberFormat.decimalPattern(
      localeName,
    );
    final String nString = nNumberFormat.format(n);

    return '$nString ساعت پیش';
  }

  @override
  String timeDays(int n) {
    final intl.NumberFormat nNumberFormat = intl.NumberFormat.decimalPattern(
      localeName,
    );
    final String nString = nNumberFormat.format(n);

    return '$nString روز پیش';
  }

  @override
  String get officialRoadmap => 'رسمی';

  @override
  String get communityRoadmap => 'جامعه';

  @override
  String get report => 'گزارش';

  @override
  String get reportBody =>
      'بگویید مشکل چیست. تیم پیشه‌یار هر گزارش را بررسی می‌کند.';

  @override
  String get reportNote => 'توضیح (اختیاری)';

  @override
  String get reportSend => 'ارسال گزارش';

  @override
  String get reportThanks => 'سپاسگزاریم. بررسی می‌کنیم.';

  @override
  String get reportWrong => 'ترجمهٔ غلط یا ضعیف';

  @override
  String get reportIrrelevant => 'بی‌ربط به ویدیو';

  @override
  String get reportPolitical => 'محتوای سیاسی';

  @override
  String get reportAdult => 'محتوای بزرگسال';

  @override
  String get reportSpam => 'هرزنامه یا تبلیغ';

  @override
  String get reportCopyright => 'حق نشر';

  @override
  String get reportOther => 'مورد دیگر';

  @override
  String get playWithSubtitles => 'پخش با این زیرنویس';

  @override
  String get cannotPlayShared => 'این ویدیو هنوز در برنامه پخش نمی‌شود.';

  @override
  String get subtitleTracks => 'زیرنویس‌ها';

  @override
  String get follow => 'دنبال کردن';

  @override
  String get following => 'دنبال می‌کنید';

  @override
  String get followers => 'دنبال‌کننده';

  @override
  String get sharedItems => 'اشتراک‌ها';

  @override
  String get points => 'امتیاز';

  @override
  String get noComments => 'هنوز نظری نیست. اولین نفر باشید.';

  @override
  String get addComment => 'نظر بنویسید';

  @override
  String get send => 'ارسال';

  @override
  String get learnSoon => 'مسیرهای یادگیری به‌زودی';

  @override
  String get learnSoonBody =>
      'دوره‌های مرتب ویدیویی دربارهٔ برنامه‌نویسی، علوم، طراحی، موسیقی، کسب‌وکار و بیشتر، هر درس با زیرنویس فارسی.';

  @override
  String get searchRoadmaps => 'جست‌وجوی دوره و موضوع';

  @override
  String lessonsCount(int n) {
    final intl.NumberFormat nNumberFormat = intl.NumberFormat.decimalPattern(
      localeName,
    );
    final String nString = nNumberFormat.format(n);

    return '$nString درس';
  }

  @override
  String lessonsDone(int done, int total) {
    final intl.NumberFormat doneNumberFormat = intl.NumberFormat.decimalPattern(
      localeName,
    );
    final String doneString = doneNumberFormat.format(done);
    final intl.NumberFormat totalNumberFormat =
        intl.NumberFormat.decimalPattern(localeName);
    final String totalString = totalNumberFormat.format(total);

    return '$doneString از $totalString درس انجام شد';
  }

  @override
  String get lessonDone => 'انجام‌شده';

  @override
  String get markDone => 'انجام شد';

  @override
  String get markNotDone => 'انجام نشده';

  @override
  String get startRoadmap => 'شروع درس ۱';

  @override
  String get continueRoadmap => 'ادامه';

  @override
  String get watchAgain => 'تماشای دوباره';

  @override
  String get pickVideo => 'یک ویدیو انتخاب کنید';

  @override
  String get pickVideoBody =>
      'یک ویدیو را از فهرست انتخاب کنید تا همین‌جا با زیرنویسش ببینید.';
}
