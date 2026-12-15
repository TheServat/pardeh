import 'package:material_ui/material_ui.dart';

/// One topic of the in-app guide: a short summary, numbered steps or paragraphs, and optional question/answer pairs.
class GuideSection {
  const GuideSection({required this.id, required this.icon, required this.title, required this.summary, this.steps = const [], this.qa = const []});

  final String id;
  final IconData icon;
  final String title;
  final String summary;
  final List<String> steps;
  final List<(String, String)> qa;

  /// All text of the topic, lower-cased, for the guide search.
  String get haystack => [title, summary, ...steps, for (final (q, a) in qa) '$q $a'].join(' ').toLowerCase();
}

/// The guide texts. Kept in one place (and in both languages side by side) so that they are reviewed together.
List<GuideSection> guideSections({required bool fa}) => fa ? _fa : _en;

const List<GuideSection> _en = [
  GuideSection(
    id: 'what',
    icon: Icons.play_circle_outline_rounded,
    title: 'What is Pisheyar?',
    summary: 'Pisheyar lets you watch videos in English with Persian and English subtitles at the same time, on any subject: programming, science, design, music, business, languages and more.',
    steps: [
      'You make the subtitles in the Pisheyar desktop app: it listens to the video, writes the English text and translates it into Persian.',
      'This phone app plays your videos with those subtitles over the video, and remembers where you stopped.',
      'Tap any word in a subtitle to see its meaning, repeat a line until you understand it, slow the video down, or read the whole transcript.',
      'Community lets you use subtitles that other people shared, and Learn gives you ordered video courses (roadmaps) on many subjects.',
    ],
  ),
  GuideSection(
    id: 'create',
    icon: Icons.desktop_windows_outlined,
    title: 'Make subtitles for a video',
    summary: 'Subtitles are made on the computer, in the Pisheyar desktop app. The phone only plays them.',
    steps: [
      'On your computer, download and install the Pisheyar desktop app from pisheyar.com.',
      'Open it and sign in. Use the same account you will use on this phone.',
      'Paste a YouTube link, or add a video file from your computer.',
      'Choose the speech model (it turns speech into English text) and the translation (English to Persian). The defaults are a good start.',
      'Press start and wait for the job to finish. A long video can take several minutes.',
      'Sign in on this phone with the same account. The video appears in "My videos" after a few seconds. Pull down on the list to refresh.',
    ],
  ),
  GuideSection(
    id: 'signin',
    icon: Icons.login_rounded,
    title: 'Sign in',
    summary: 'You sign in once in the browser and approve this phone with a short code. The app never sees your password.',
    steps: [
      'Tap "Sign in with Pisheyar". The browser opens the Pisheyar sign-in page.',
      'Sign in with email and password, or with Google, Telegram or Bale.',
      'Check that the code on the page is the same as the code shown in the app, then approve.',
      'Return to the app. It signs in by itself. If the browser did not open, tap "Open the sign-in page" and type the code at pisheyar.com/device.',
    ],
  ),
  GuideSection(
    id: 'player',
    icon: Icons.smart_display_outlined,
    title: 'Using the player',
    summary: 'Everything for studying a video is on the screen.',
    steps: [
      'Subtitle modes: English and Persian together, English only, Persian only, or off. Change them under the video or with the CC button.',
      'Tap a word in a subtitle to see its meaning. The video pauses and continues when you close the card.',
      'Repeat a line: tap the repeat button to loop the current line. For a longer part use A-B repeat in the More menu.',
      'Speed: slow a fast speaker down to 0.5x or 0.75x.',
      'Skip: double-tap the left or right side of the video to jump 10 seconds. Swipe the subtitle left or right to move to the previous or next line.',
      'Transcript: the whole text under the video. The current line is highlighted; tap any line to jump there.',
      'Landscape: turn the phone, or tap the full screen button, for a full-screen video. Lock the controls so a touch cannot interrupt you.',
    ],
  ),
  GuideSection(
    id: 'community',
    icon: Icons.groups_outlined,
    title: 'Community subtitles',
    summary: 'People can share the subtitles they made. You can use them for videos you have no subtitles for.',
    steps: [
      'Open the Community tab to see what people shared: the newest, the top rated, or search by title.',
      'Open a card to see the subtitle, who made it and its stars. Tap "Play with these subtitles" to watch.',
      'In the player, open More > Community subtitles to switch a video to a shared subtitle, or back to yours.',
      'Give stars to good subtitles. They help others find the best ones.',
      'If a subtitle is wrong, spam, or inappropriate, tap Report, choose a reason and add a note if you like. Reports are reviewed by the Pisheyar team.',
    ],
  ),
  GuideSection(
    id: 'learn',
    icon: Icons.route_outlined,
    title: 'Learning paths',
    summary: 'A roadmap is an ordered list of videos on one subject, each with chosen subtitles.',
    steps: [
      'Open the Learn tab and pick a category or search, for example Python, web development, physics or English conversation.',
      'Official roadmaps are made by Pisheyar. Community roadmaps are made by users and show the author.',
      'Open a roadmap and start with lesson 1. The app remembers which lessons you finished.',
      'Roadmaps are created on the Pisheyar website for now. In the app you can follow them and report a problem.',
    ],
  ),
  GuideSection(
    id: 'sync',
    icon: Icons.sync_rounded,
    title: 'Sync between devices',
    summary: 'Your videos and your place in each video follow your account.',
    steps: [
      'Subtitles you make on the desktop appear on every phone or TV signed in with the same account.',
      'Where you stopped is saved every few seconds and shared, so you can continue on another device.',
      'Videos and subtitles you opened once are kept on the device, so they also work offline.',
    ],
  ),
  GuideSection(
    id: 'help',
    icon: Icons.build_circle_outlined,
    title: 'Something is not working',
    summary: 'The most common problems and what to do.',
    qa: [
      ('My video does not appear in the list', 'Check that the job finished in the desktop app and that you are signed in with the same account on both. Then pull down on the list to refresh. Videos marked private are never sent to the phone.'),
      ('The video plays but there are no subtitles', 'Open the subtitle button (CC) and check the mode is not "Off". Then open More > Community subtitles: the video may have only a shared subtitle. If the desktop app has not finished translating, wait for it and refresh.'),
      ('Sign-in does not finish', 'Make sure the code in the browser is the same as in the app, that you approved it, and that the code did not expire (it lasts a few minutes). If it did, go back and start again. Check your internet connection.'),
      ('"This video cannot be played in the app"', 'The owner of the video does not allow playing it outside YouTube. Tap "Open on YouTube" to watch it there. The subtitles cannot be shown over the YouTube app.'),
      ('The app says I am offline', 'Saved videos and subtitles still work. When the connection is back, pull down on the list to refresh.'),
    ],
  ),
];

const List<GuideSection> _fa = [
  GuideSection(
    id: 'what',
    icon: Icons.play_circle_outline_rounded,
    title: 'پیشه‌یار چیست؟',
    summary: 'پیشه‌یار به شما کمک می‌کند ویدیوهای انگلیسی را با زیرنویس فارسی و انگلیسی هم‌زمان ببینید، دربارهٔ هر موضوعی: برنامه‌نویسی، علوم، طراحی، موسیقی، کسب‌وکار، زبان و بیشتر.',
    steps: [
      'زیرنویس‌ها را در برنامهٔ رایانهٔ پیشه‌یار می‌سازید: برنامه به ویدیو گوش می‌دهد، متن انگلیسی را می‌نویسد و به فارسی ترجمه می‌کند.',
      'این برنامه ویدیوهای شما را با همان زیرنویس‌ها روی تصویر پخش می‌کند و یادش می‌ماند کجا مانده‌اید.',
      'روی هر واژهٔ زیرنویس بزنید تا معنی‌اش را ببینید، یک خط را تا فهمیدنش تکرار کنید، ویدیو را آهسته‌تر کنید یا کل متن را بخوانید.',
      'بخش «جامعه» زیرنویس‌هایی را که دیگران به اشتراک گذاشته‌اند در اختیار شما می‌گذارد و «یادگیری» دوره‌های مرتب ویدیویی (نقشه‌راه) را در موضوع‌های گوناگون.',
    ],
  ),
  GuideSection(
    id: 'create',
    icon: Icons.desktop_windows_outlined,
    title: 'ساخت زیرنویس برای یک ویدیو',
    summary: 'زیرنویس روی رایانه و در برنامهٔ رایانهٔ پیشه‌یار ساخته می‌شود. گوشی فقط آن را پخش می‌کند.',
    steps: [
      'روی رایانه، برنامهٔ رایانهٔ پیشه‌یار را از pisheyar.com دریافت و نصب کنید.',
      'برنامه را باز کنید و وارد شوید؛ با همان حسابی که روی این گوشی هم وارد می‌شوید.',
      'پیوند یک ویدیوی یوتیوب را بچسبانید یا یک فایل ویدیو از رایانه‌تان اضافه کنید.',
      'مدل تبدیل گفتار (گفتار را به متن انگلیسی درمی‌آورد) و ترجمه (انگلیسی به فارسی) را انتخاب کنید. گزینه‌های پیش‌فرض برای شروع خوب‌اند.',
      'شروع را بزنید و تا پایان کار صبر کنید. ویدیوی بلند ممکن است چند دقیقه طول بکشد.',
      'روی این گوشی با همان حساب وارد شوید. ویدیو پس از چند ثانیه در «ویدیوهای من» می‌آید. برای تازه‌سازی، فهرست را به پایین بکشید.',
    ],
  ),
  GuideSection(
    id: 'signin',
    icon: Icons.login_rounded,
    title: 'ورود به حساب',
    summary: 'یک بار در مرورگر وارد می‌شوید و این گوشی را با یک کد کوتاه تأیید می‌کنید. برنامه رمز شما را هرگز نمی‌بیند.',
    steps: [
      'روی «ورود با حساب پیشه‌یار» بزنید. مرورگر صفحهٔ ورود پیشه‌یار را باز می‌کند.',
      'با ایمیل و رمز، یا با گوگل، تلگرام یا بله وارد شوید.',
      'ببینید کد صفحه با کدی که در برنامه نشان داده شده یکی است و سپس تأیید کنید.',
      'به برنامه برگردید. خودش وارد می‌شود. اگر مرورگر باز نشد، «باز کردن صفحهٔ ورود» را بزنید و کد را در pisheyar.com/device بنویسید.',
    ],
  ),
  GuideSection(
    id: 'player',
    icon: Icons.smart_display_outlined,
    title: 'کار با پخش‌کننده',
    summary: 'هر چه برای مطالعهٔ یک ویدیو لازم است روی صفحه هست.',
    steps: [
      'حالت زیرنویس: انگلیسی و فارسی با هم، فقط انگلیسی، فقط فارسی یا خاموش. زیر ویدیو یا با دکمهٔ CC عوض‌اش کنید.',
      'روی واژهٔ زیرنویس بزنید تا معنی‌اش را ببینید. ویدیو می‌ایستد و با بستن کارت ادامه می‌دهد.',
      'تکرار یک خط: دکمهٔ تکرار، خط جاری را تکرار می‌کند. برای بخش بلندتر از «تکرار الف-ب» در منوی «بیشتر» استفاده کنید.',
      'سرعت: گویندهٔ تند را تا ۰٫۵ یا ۰٫۷۵ برابر آهسته کنید.',
      'پرش: روی سمت چپ یا راست ویدیو دو بار بزنید تا ۱۰ ثانیه بپرد. زیرنویس را به چپ یا راست بکشید تا به خط قبلی یا بعدی بروید.',
      'متن کامل: همهٔ متن زیر ویدیو. خط جاری پررنگ است؛ روی هر خط بزنید تا به آنجا بپرد.',
      'افقی: گوشی را بچرخانید یا دکمهٔ تمام‌صفحه را بزنید. کنترل‌ها را قفل کنید تا لمس اتفاقی مزاحم نشود.',
    ],
  ),
  GuideSection(
    id: 'community',
    icon: Icons.groups_outlined,
    title: 'زیرنویس جامعه',
    summary: 'افراد می‌توانند زیرنویس‌هایی را که ساخته‌اند به اشتراک بگذارند. برای ویدیوهایی که زیرنویس ندارید می‌توانید از آن‌ها استفاده کنید.',
    steps: [
      'تب «جامعه» را باز کنید تا آنچه به اشتراک گذاشته شده را ببینید: تازه‌ترین‌ها، برترین‌ها یا جست‌وجو با عنوان.',
      'یک کارت را باز کنید تا زیرنویس، سازنده و ستاره‌هایش را ببینید. با «پخش با این زیرنویس» تماشا کنید.',
      'در پخش‌کننده از «بیشتر» > «زیرنویس جامعه» می‌توانید زیرنویس یک ویدیو را با زیرنویس اشتراکی یا دوباره با زیرنویس خودتان عوض کنید.',
      'به زیرنویس‌های خوب ستاره بدهید تا دیگران بهترین‌ها را پیدا کنند.',
      'اگر زیرنویسی غلط، هرزنامه یا نامناسب است، «گزارش» را بزنید، دلیل را انتخاب کنید و در صورت تمایل توضیح بنویسید. گزارش‌ها را تیم پیشه‌یار بررسی می‌کند.',
    ],
  ),
  GuideSection(
    id: 'learn',
    icon: Icons.route_outlined,
    title: 'مسیرهای یادگیری',
    summary: 'نقشه‌راه فهرستی مرتب از ویدیوها در یک موضوع است که هرکدام زیرنویس انتخاب‌شده دارند.',
    steps: [
      'تب «یادگیری» را باز کنید و یک دسته را انتخاب کنید یا جست‌وجو کنید؛ مثلاً پایتون، توسعهٔ وب، فیزیک یا مکالمهٔ انگلیسی.',
      'نقشه‌راه‌های رسمی را پیشه‌یار ساخته است. نقشه‌راه‌های جامعه را کاربران ساخته‌اند و سازنده نشان داده می‌شود.',
      'یک نقشه‌راه را باز کنید و از درس ۱ شروع کنید. برنامه یادش می‌ماند کدام درس‌ها را تمام کرده‌اید.',
      'فعلاً ساخت نقشه‌راه در وب‌سایت پیشه‌یار انجام می‌شود. در برنامه می‌توانید آن‌ها را دنبال کنید و مشکل را گزارش دهید.',
    ],
  ),
  GuideSection(
    id: 'sync',
    icon: Icons.sync_rounded,
    title: 'همگام‌سازی بین دستگاه‌ها',
    summary: 'ویدیوها و جای شما در هر ویدیو همراه حساب‌تان است.',
    steps: [
      'زیرنویسی که روی رایانه می‌سازید روی هر گوشی یا تلویزیونِ واردشده با همان حساب دیده می‌شود.',
      'جایی که مانده‌اید هر چند ثانیه ذخیره و هم‌رسانی می‌شود، پس روی دستگاه دیگر ادامه می‌دهید.',
      'ویدیو و زیرنویسی که یک بار باز کرده‌اید روی دستگاه می‌ماند و بدون اینترنت هم کار می‌کند.',
    ],
  ),
  GuideSection(
    id: 'help',
    icon: Icons.build_circle_outlined,
    title: 'چیزی کار نمی‌کند',
    summary: 'رایج‌ترین مشکل‌ها و کاری که باید کرد.',
    qa: [
      ('ویدیوی من در فهرست نیست', 'ببینید کار در برنامهٔ رایانه تمام شده باشد و روی هر دو دستگاه با یک حساب وارد شده باشید. سپس فهرست را به پایین بکشید تا تازه شود. ویدیوهای خصوصی هرگز به گوشی فرستاده نمی‌شوند.'),
      ('ویدیو پخش می‌شود ولی زیرنویس نیست', 'دکمهٔ زیرنویس (CC) را باز کنید و ببینید حالت «خاموش» نباشد. سپس «بیشتر» > «زیرنویس جامعه» را ببینید: شاید ویدیو فقط زیرنویس اشتراکی دارد. اگر ترجمه در برنامهٔ رایانه تمام نشده، صبر کنید و تازه‌سازی کنید.'),
      ('ورود کامل نمی‌شود', 'مطمئن شوید کد مرورگر با کد برنامه یکی است، تأیید کرده‌اید و کد منقضی نشده است (چند دقیقه اعتبار دارد). اگر منقضی شد برگردید و دوباره شروع کنید. اتصال اینترنت را هم بررسی کنید.'),
      ('«این ویدیو در برنامه پخش نمی‌شود»', 'صاحب ویدیو اجازهٔ پخش بیرون از یوتیوب را نداده است. با «باز کردن در یوتیوب» آنجا ببینید. زیرنویس روی برنامهٔ یوتیوب نشان داده نمی‌شود.'),
      ('برنامه می‌گوید آفلاین هستم', 'ویدیو و زیرنویس‌های ذخیره‌شده کار می‌کنند. وقتی اتصال برگشت، فهرست را به پایین بکشید.'),
    ],
  ),
];
