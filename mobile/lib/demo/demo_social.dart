import 'dart:async';

import '../data/meaning_source.dart';
import '../data/social_repositories.dart';
import '../domain/entities.dart';
import '../domain/social.dart';

/// Canned community, roadmap and dictionary data for demo builds (OLY_DEMO), kept in memory. Writes behave like a
/// real server would: they take a moment, and the answer is the new truth.

typedef _Lines = List<(String, String)>; // (English, Persian)

final Map<String, _Lines> _lineSets = {
  'python': [
    ('A variable is a name for a value.', 'متغیر نامی برای یک مقدار است.'),
    ('A list keeps many values in order.', 'فهرست چند مقدار را به ترتیب نگه می‌دارد.'),
    ('A function runs the same steps again and again.', 'تابع همان گام‌ها را بارها اجرا می‌کند.'),
    ('Indentation tells Python what belongs together.', 'تورفتگی به پایتون می‌گوید چه چیزهایی با هم‌اند.'),
  ],
  'web': [
    ('HTML describes what is on the page.', 'اچ‌تی‌ام‌ال می‌گوید روی صفحه چه چیزی هست.'),
    ('CSS decides how it looks.', 'سی‌اس‌اس ظاهرش را تعیین می‌کند.'),
    ('JavaScript makes the page react to the user.', 'جاوااسکریپت صفحه را به کاربر واکنش‌پذیر می‌کند.'),
    ('The browser turns all of this into pixels.', 'مرورگر همهٔ این‌ها را به پیکسل تبدیل می‌کند.'),
  ],
  'physics': [
    ('Force equals mass times acceleration.', 'نیرو برابر است با جرم ضرب‌در شتاب.'),
    ('Energy is never lost, it only changes form.', 'انرژی هرگز از بین نمی‌رود، فقط شکلش عوض می‌شود.'),
    ('Light behaves like a wave and like a particle.', 'نور هم مثل موج رفتار می‌کند هم مثل ذره.'),
    ('Gravity bends the path of everything that moves.', 'گرانش مسیر هر چیزی را که حرکت می‌کند خم می‌کند.'),
  ],
  'math': [
    ('A vector has a length and a direction.', 'بردار طول و جهت دارد.'),
    ('Adding vectors means following one after another.', 'جمع بردارها یعنی دنبال هم رفتن.'),
    ('A neural network is just layers of simple functions.', 'شبکهٔ عصبی فقط لایه‌هایی از تابع‌های ساده است.'),
    ('Every layer learns a slightly better picture.', 'هر لایه تصویر کمی بهتری یاد می‌گیرد.'),
  ],
  'english': [
    ('Could you tell me where the station is?', 'می‌توانید بگویید ایستگاه کجاست؟'),
    ('I would like a table for two, please.', 'یک میز دو نفره می‌خواهم، لطفاً.'),
    ('Sorry, I did not catch that. Could you repeat it?', 'ببخشید، متوجه نشدم. می‌شود تکرار کنید؟'),
    ('That sounds great, let us do it.', 'عالی به نظر می‌رسد، بیایید انجامش بدهیم.'),
  ],
  'design': [
    ('Good design is mostly about what you leave out.', 'طراحی خوب بیشتر دربارهٔ چیزهایی است که کنار می‌گذارید.'),
    ('Contrast guides the eye to what matters.', 'کنتراست چشم را به چیز مهم می‌برد.'),
    ('Spacing is the quiet part of every layout.', 'فاصله‌گذاری بخش آرام هر چیدمان است.'),
    ('Pick two typefaces and stay with them.', 'دو فونت انتخاب کنید و به آن‌ها وفادار بمانید.'),
  ],
  'music': [
    ('A chord is three or more notes played together.', 'آکورد سه نت یا بیشتر است که با هم نواخته می‌شوند.'),
    ('The rhythm is what you tap your foot to.', 'ریتم همان چیزی است که با پایتان می‌کوبید.'),
    ('Start slowly and speed up when it feels easy.', 'آهسته شروع کنید و وقتی راحت شد تندتر کنید.'),
    ('Listening is half of playing.', 'گوش دادن نیمی از نواختن است.'),
  ],
  'business': [
    ('A good product solves one problem really well.', 'محصول خوب یک مشکل را واقعاً خوب حل می‌کند.'),
    ('Talk to your customers before you build.', 'پیش از ساختن با مشتریان حرف بزنید.'),
    ('Cash flow keeps a company alive.', 'جریان نقدینگی شرکت را زنده نگه می‌دارد.'),
    ('Small experiments teach you faster than big plans.', 'آزمایش‌های کوچک سریع‌تر از برنامه‌های بزرگ یاد می‌دهند.'),
  ],
};

String _ts(double s) {
  final h = (s ~/ 3600).toString().padLeft(2, '0');
  final m = ((s % 3600) ~/ 60).toString().padLeft(2, '0');
  final sec = (s % 60).toStringAsFixed(3).padLeft(6, '0');
  return '$h:$m:$sec';
}

/// WebVTT for a demo track id such as `dm-python-fa` (set key, then language), or null when the id is not a demo one.
String? demoTrackVtt(String trackId) {
  final parts = trackId.split('-');
  if (parts.length < 3 || parts.first != 'dm') return null;
  final lines = _lineSets[parts[1]];
  if (lines == null) return null;
  final fa = parts.last == 'fa';
  final b = StringBuffer('WEBVTT\n\n');
  var t = 1.0;
  var i = 0;
  while (t < 900) {
    final (en, p) = lines[i % lines.length];
    b.write('${_ts(t)} --> ${_ts(t + 3.6)}\n${fa ? p : en}\n\n');
    t += 4.0;
    i++;
  }
  return b.toString();
}

List<TrackRef> _tracks(String set) => [
      TrackRef(id: 'dm-$set-en', language: 'en', source: TrackSource.community),
      TrackRef(id: 'dm-$set-fa', language: 'fa', source: TrackSource.community),
    ];

const Contributor _sara = Contributor(id: 'u1', handle: 'sara_codes', name: 'سارا احمدی', bio: 'مهندس نرم‌افزار. زیرنویس دوره‌های برنامه‌نویسی را می‌سازم.', followers: 1280, shared: 34, points: 2410);
const Contributor _arman = Contributor(id: 'u2', handle: 'arman', name: 'آرمان کیانی', bio: 'دانشجوی فیزیک. عاشق توضیح‌های دیداری.', followers: 860, shared: 21, points: 1730);
const Contributor _mina = Contributor(id: 'u3', handle: 'mina_design', name: 'مینا رحیمی', bio: 'طراح رابط کاربری، مترجم ویدیوهای طراحی.', followers: 540, shared: 17, points: 1210);
const Contributor _daniel = Contributor(id: 'u4', handle: 'daniel', name: 'Daniel Moore', bio: 'English teacher. I add Persian subtitles with help from friends.', followers: 2210, shared: 52, points: 3380);
const Contributor _nima = Contributor(id: 'u5', handle: 'nima.m', name: 'نیما مرادی', bio: 'نوازندهٔ گیتار و مدرس موسیقی.', followers: 310, shared: 9, points: 640);
const Contributor _leila = Contributor(id: 'u6', handle: 'leila_b', name: 'لیلا بهرامی', bio: 'مشاور کسب‌وکار. ویدیوهای کارآفرینی را ترجمه می‌کنم.', followers: 420, shared: 12, points: 870);
const Contributor _me = Contributor(id: 'me', handle: 'demo', name: 'کاربر نمایشی');

const List<Contributor> _people = [_sara, _arman, _mina, _daniel, _nima, _leila];

class _P {
  const _P(this.id, this.title, this.channel, this.yt, this.dur, this.author, this.set, this.ago, this.langs, this.stars, this.comments, this.saves, this.topic);
  final String id, title, channel, yt, set, topic;
  final double dur;
  final Contributor author;
  final Duration ago;
  final List<String> langs;
  final int stars, comments, saves;
}

const List<_P> _posts = [
  _P('p1', 'Python for Beginners: variables and lists', 'Programming with Mosh', 'kqtD5dpn9C8', 2160, _sara, 'python', Duration(minutes: 14), ['en', 'fa'], 86, 12, 40, 'programming'),
  _P('p2', 'But what is a neural network?', '3Blue1Brown', 'aircAruvnKk', 1100, _arman, 'math', Duration(hours: 2), ['en', 'fa'], 214, 31, 120, 'science'),
  _P('p3', 'Learn JavaScript: a full course', 'freeCodeCamp', 'PkZNo7MFNFg', 12000, _sara, 'web', Duration(hours: 5), ['en', 'fa'], 142, 18, 77, 'programming'),
  _P('p4', 'Essence of linear algebra: vectors', '3Blue1Brown', 'fNk_zzaMoSs', 600, _arman, 'math', Duration(hours: 9), ['en', 'fa'], 97, 9, 51, 'science'),
  _P('p5', 'Big Buck Bunny, with Persian subtitles', 'Blender', 'aqz-KE-bpKQ', 635, _daniel, 'english', Duration(days: 1, hours: 2), ['en', 'fa'], 63, 5, 22, 'english'),
  _P('p6', 'Everyday English: asking for help', 'Pisheyar Community', 'eRsGyueVLvQ', 888, _daniel, 'english', Duration(days: 1, hours: 8), ['en', 'fa'], 120, 22, 95, 'english'),
  _P('p7', 'Design basics: contrast and spacing', 'The Futur', 'R6MlUcmOul8', 734, _mina, 'design', Duration(days: 2), ['en', 'fa'], 58, 7, 33, 'design'),
  _P('p8', 'Guitar chords for complete beginners', 'Justin Guitar', 'dQw4w9WgXcQ', 1500, _nima, 'music', Duration(days: 3), ['en', 'fa'], 44, 4, 19, 'music'),
  _P('p9', 'How to talk to your first customers', 'Y Combinator', 'kqtD5dpn9C8', 1800, _leila, 'business', Duration(days: 4), ['en', 'fa'], 71, 11, 38, 'business'),
  _P('p10', 'Intro to classical mechanics', 'MIT OpenCourseWare', 'aircAruvnKk', 2700, _arman, 'physics', Duration(days: 6), ['en'], 39, 3, 14, 'science'),
];

class DemoCommunityRepository implements CommunityRepository {
  DemoCommunityRepository() {
    final now = DateTime.now();
    for (final p in _posts) {
      _items[p.id] = CommunityPost(
        id: p.id,
        title: p.title,
        channel: p.channel,
        durationS: p.dur,
        youtubeId: p.yt,
        thumbnailUrl: 'https://i.ytimg.com/vi/${p.yt}/hqdefault.jpg',
        languages: p.langs,
        author: p.author,
        createdAt: now.subtract(p.ago),
        cueEn: _lineSets[p.set]!.first.$1,
        cueFa: _lineSets[p.set]!.first.$2,
        topic: p.topic,
        stars: Counter(p.stars, p.id == 'p2'),
        comments: p.comments,
        saves: Counter(p.saves, p.id == 'p5'),
        tracks: [
          for (final t in _tracks(p.set))
            if (p.langs.contains(t.language)) SharedTrack(ref: t, revisionId: '${p.id}-${t.language}', starsAverage: 4.2 + (p.stars % 7) / 10, starsCount: p.stars ~/ 3 + 2, author: p.author),
        ],
      );
    }
    _comments['p2'] = [
      Comment(id: 'c1', author: _mina, text: 'ترجمه خیلی روان است، ممنون!', createdAt: now.subtract(const Duration(hours: 1))),
      Comment(id: 'c2', author: _daniel, text: 'Great explanation. The Persian line helped me a lot.', createdAt: now.subtract(const Duration(minutes: 40))),
    ];
  }

  final Map<String, CommunityPost> _items = {};
  final Map<String, List<Comment>> _comments = {};
  final Set<String> _following = {'u1', 'u4'};
  final Map<String, int> _followers = {for (final p in _people) p.id: p.followers};

  @override
  CommunityCaps get caps => const CommunityCaps(comments: true, saves: true, follows: true, profiles: true);

  Future<void> _latency([int ms = 320]) => Future<void>.delayed(Duration(milliseconds: ms));

  Contributor _person(Contributor c) => c.copyWith(followedByMe: _following.contains(c.id), followers: _followers[c.id]);

  CommunityPost _view(CommunityPost p) => p.copyWith(author: _person(p.author));

  @override
  Future<FeedPage> feed(FeedQuery q, {String? cursor}) async {
    await _latency();
    var list = _items.values.toList();
    final s = q.search.trim().toLowerCase();
    if (s.isNotEmpty) list = list.where((p) => p.title.toLowerCase().contains(s) || (p.channel ?? '').toLowerCase().contains(s) || p.author.name.toLowerCase().contains(s)).toList();
    if (q.language != null) list = list.where((p) => p.languages.contains(q.language)).toList();
    if (q.authorId != null) list = list.where((p) => p.author.id == q.authorId).toList();
    switch (q.tab) {
      case FeedTab.latest:
        list.sort((a, b) => b.createdAt.compareTo(a.createdAt));
      case FeedTab.top:
        list.sort((a, b) => b.stars.count.compareTo(a.stars.count));
      case FeedTab.forYou:
        list.sort((a, b) => (b.stars.count * 0.6 + b.createdAt.millisecondsSinceEpoch / 6e7).compareTo(a.stars.count * 0.6 + a.createdAt.millisecondsSinceEpoch / 6e7));
      case FeedTab.following:
        list = list.where((p) => _following.contains(p.author.id)).toList()..sort((a, b) => b.createdAt.compareTo(a.createdAt));
    }
    const page = 5;
    final from = int.tryParse(cursor ?? '') ?? 0;
    final slice = list.skip(from).take(page).map(_view).toList();
    return FeedPage(slice, nextCursor: from + page < list.length ? '${from + page}' : null);
  }

  @override
  Future<List<Contributor>> topContributors() async {
    await _latency(200);
    final all = [..._people]..sort((a, b) => b.points.compareTo(a.points));
    return all.map(_person).toList();
  }

  @override
  Future<Contributor> profile(String id) async {
    await _latency(200);
    final c = _people.where((p) => p.id == id).firstOrNull;
    if (c == null) throw StateError('unknown user');
    return _person(c);
  }

  @override
  Future<CommunityPost> post(String id) async {
    await _latency(150);
    final p = _items[id];
    if (p == null) throw StateError('unknown post');
    return _view(p);
  }

  @override
  Future<Counter> setStar(CommunityPost post, bool on) async {
    await _latency();
    final p = _items[post.id]!;
    final next = p.stars.toggled(on);
    _items[post.id] = p.copyWith(stars: next);
    return next;
  }

  @override
  Future<Counter> setSave(String postId, bool on) async {
    await _latency(250);
    final p = _items[postId]!;
    final next = p.saves.toggled(on);
    _items[postId] = p.copyWith(saves: next);
    return next;
  }

  @override
  Future<bool> setFollow(String userId, bool on) async {
    await _latency(250);
    if (on && _following.add(userId)) _followers[userId] = (_followers[userId] ?? 0) + 1;
    if (!on && _following.remove(userId)) _followers[userId] = (_followers[userId] ?? 1) - 1;
    return on;
  }

  @override
  Future<List<Comment>> comments(String postId) async {
    await _latency(250);
    return List.of(_comments[postId] ?? const []);
  }

  @override
  Future<Comment> addComment(String postId, String text, {required String clientId}) async {
    await _latency(300);
    final list = _comments.putIfAbsent(postId, () => []);
    final existing = list.where((c) => c.id == clientId).firstOrNull; // a retried send lands once
    if (existing != null) return existing;
    final c = Comment(id: clientId, author: _me, text: text, createdAt: DateTime.now());
    list.add(c);
    final p = _items[postId]!;
    _items[postId] = p.copyWith(comments: p.comments + 1);
    return c;
  }

  @override
  Future<void> report(String postId, ReportReason reason, {String? note}) => _latency(350);
}

// ---- learning roadmaps ----

const List<LearnCategory> _categories = [
  LearnCategory(id: 'programming', name: 'Programming', nameFa: 'برنامه‌نویسی', icon: 'code', children: [LearnCategory(id: 'python', name: 'Python', nameFa: 'پایتون', icon: 'code'), LearnCategory(id: 'web', name: 'Web development', nameFa: 'توسعهٔ وب', icon: 'code')]),
  LearnCategory(id: 'science', name: 'Science', nameFa: 'علوم', icon: 'science', children: [LearnCategory(id: 'physics', name: 'Physics', nameFa: 'فیزیک', icon: 'science'), LearnCategory(id: 'maths', name: 'Maths and AI', nameFa: 'ریاضی و هوش مصنوعی', icon: 'science')]),
  LearnCategory(id: 'language', name: 'Languages', nameFa: 'زبان', icon: 'language', children: [LearnCategory(id: 'english', name: 'English conversation', nameFa: 'مکالمهٔ انگلیسی', icon: 'language')]),
  LearnCategory(id: 'design', name: 'Design', nameFa: 'طراحی', icon: 'design'),
  LearnCategory(id: 'music', name: 'Music', nameFa: 'موسیقی', icon: 'music'),
  LearnCategory(id: 'business', name: 'Business', nameFa: 'کسب‌وکار', icon: 'business'),
];

class _R {
  const _R(this.id, this.title, this.desc, this.cat, this.origin, this.author, this.set, this.followers, this.cover, this.lessons);
  final String id, title, desc, cat, set, cover;
  final RoadmapOrigin origin;
  final Contributor? author;
  final int followers;
  final List<(String, String, double)> lessons; // (title, youtube id, seconds)
}

const List<_R> _roadmaps = [
  _R('r1', 'Python from zero', 'Variables, lists, functions and your first small programs.', 'python', RoadmapOrigin.official, null, 'python', 5400, 'kqtD5dpn9C8', [
    ('Install Python and write hello world', 'kqtD5dpn9C8', 900), ('Variables and types', 'rfscVS0vtbw', 1260), ('Lists and loops', 'kqtD5dpn9C8', 1500), ('Functions', 'rfscVS0vtbw', 1320), ('A small project', 'kqtD5dpn9C8', 1800),
  ]),
  _R('r2', 'Web development in 8 steps', 'HTML, CSS and JavaScript, then a real page.', 'web', RoadmapOrigin.community, _sara, 'web', 2100, 'PkZNo7MFNFg', [
    ('How the web works', 'PkZNo7MFNFg', 840), ('HTML structure', 'PkZNo7MFNFg', 1200), ('CSS layout', 'PkZNo7MFNFg', 1500), ('JavaScript basics', 'PkZNo7MFNFg', 1800), ('Build a landing page', 'PkZNo7MFNFg', 2100),
  ]),
  _R('r3', 'Physics: motion and energy', 'Force, energy and light, with the ideas before the formulas.', 'physics', RoadmapOrigin.official, null, 'physics', 1800, 'aircAruvnKk', [
    ('Motion and speed', 'aircAruvnKk', 900), ('Newton\'s laws', 'fNk_zzaMoSs', 1100), ('Energy', 'aircAruvnKk', 1200), ('Waves and light', 'fNk_zzaMoSs', 1300),
  ]),
  _R('r4', 'Everyday English conversation', 'Real phrases for the street, the cafe and work.', 'english', RoadmapOrigin.official, null, 'english', 9300, 'aqz-KE-bpKQ', [
    ('Greetings and small talk', 'aqz-KE-bpKQ', 600), ('Asking for help', 'eRsGyueVLvQ', 780), ('At the restaurant', 'aqz-KE-bpKQ', 700), ('On the phone', 'eRsGyueVLvQ', 900), ('Giving opinions', 'aqz-KE-bpKQ', 840), ('Telling a story', 'eRsGyueVLvQ', 960),
  ]),
  _R('r5', 'Linear algebra and neural networks', 'The maths behind machine learning, visually.', 'maths', RoadmapOrigin.community, _arman, 'math', 3300, 'aircAruvnKk', [
    ('Vectors', 'fNk_zzaMoSs', 600), ('Matrices as transformations', 'fNk_zzaMoSs', 900), ('What is a neural network', 'aircAruvnKk', 1100), ('How a network learns', 'aircAruvnKk', 1200),
  ]),
  _R('r6', 'Design basics for non-designers', 'Contrast, spacing, type and colour in a weekend.', 'design', RoadmapOrigin.community, _mina, 'design', 1250, 'R6MlUcmOul8', [
    ('What makes a design good', 'R6MlUcmOul8', 700), ('Contrast and hierarchy', 'R6MlUcmOul8', 740), ('Spacing and layout', 'R6MlUcmOul8', 800), ('Type and colour', 'R6MlUcmOul8', 760),
  ]),
  _R('r7', 'Guitar: the first month', 'Chords, rhythm and your first three songs.', 'music', RoadmapOrigin.community, _nima, 'music', 640, 'dQw4w9WgXcQ', [
    ('Holding the guitar', 'dQw4w9WgXcQ', 600), ('Your first chords', 'dQw4w9WgXcQ', 900), ('Rhythm and strumming', 'dQw4w9WgXcQ', 840), ('Three easy songs', 'dQw4w9WgXcQ', 1200),
  ]),
  _R('r8', 'Start a small business', 'From idea to first customers.', 'business', RoadmapOrigin.official, null, 'business', 2900, 'kqtD5dpn9C8', [
    ('Find a real problem', 'kqtD5dpn9C8', 900), ('Talk to customers', 'kqtD5dpn9C8', 1100), ('Build a small test', 'kqtD5dpn9C8', 1000), ('Money basics', 'kqtD5dpn9C8', 1200),
  ]),
];

class DemoLearnRepository implements LearnRepository {
  DemoLearnRepository() {
    // A little progress so the lists show bars from the start.
    _done['r1'] = {'r1-0', 'r1-1'};
    _done['r4'] = {'r4-0'};
  }

  final Map<String, Set<String>> _done = {};

  @override
  bool get available => true;

  Future<void> _latency([int ms = 300]) => Future<void>.delayed(Duration(milliseconds: ms));

  Roadmap _summary(_R r) => Roadmap(id: r.id, title: r.title, description: r.desc, categoryId: r.cat, origin: r.origin, author: r.author, lessonCount: r.lessons.length, followers: r.followers, doneCount: (_done[r.id] ?? const {}).length, coverYoutubeId: r.cover, updatedAt: DateTime.now().subtract(const Duration(days: 3)));

  @override
  Future<List<LearnCategory>> categories() async {
    await _latency(150);
    return _categories;
  }

  bool _inCategory(String roadmapCat, String? wanted) {
    if (wanted == null) return true;
    if (roadmapCat == wanted) return true;
    final parent = _categories.where((c) => c.id == wanted).firstOrNull;
    return parent != null && parent.children.any((c) => c.id == roadmapCat);
  }

  @override
  Future<List<Roadmap>> roadmaps({String? categoryId, RoadmapOrigin? origin, String query = ''}) async {
    await _latency();
    final q = query.trim().toLowerCase();
    return [
      for (final r in _roadmaps)
        if (_inCategory(r.cat, categoryId) && (origin == null || r.origin == origin) && (q.isEmpty || r.title.toLowerCase().contains(q) || r.desc.toLowerCase().contains(q) || r.cat.contains(q) || (r.author?.name.toLowerCase().contains(q) ?? false))) _summary(r),
    ];
  }

  @override
  Future<List<String>> suggest(String query) async {
    final q = query.trim().toLowerCase();
    if (q.isEmpty) return const [];
    return [
      for (final r in _roadmaps)
        if (r.title.toLowerCase().contains(q)) r.title,
      for (final c in _categories) ...[
        if (c.name.toLowerCase().contains(q)) c.name,
        for (final k in c.children) if (k.name.toLowerCase().contains(q)) k.name,
      ],
    ].take(5).toList();
  }

  @override
  Future<Roadmap> detail(String id) async {
    await _latency();
    final r = _roadmaps.where((r) => r.id == id).firstOrNull;
    if (r == null) throw StateError('unknown roadmap');
    final done = _done[id] ?? const {};
    return _summary(r).withLessons([
      for (final (i, (title, yt, dur)) in r.lessons.indexed) Lesson(id: '$id-$i', title: title, youtubeId: yt, durationS: dur, tracks: _tracks(r.set), done: done.contains('$id-$i')),
    ]);
  }

  @override
  Future<void> setLessonDone(String roadmapId, String lessonId, bool done) async {
    await _latency(200);
    final s = _done.putIfAbsent(roadmapId, () => {});
    done ? s.add(lessonId) : s.remove(lessonId);
  }

  @override
  Future<void> report(String roadmapId, ReportReason reason, {String? note}) => _latency(300);
}

/// Tiny dictionary for the words of the demo subtitles.
class DemoMeaningSource implements MeaningSource {
  const DemoMeaningSource();

  static const Map<String, WordMeaning> _en = {
    'forest': WordMeaning(word: 'forest', meaning: 'جنگل', partOfSpeech: 'noun', phonetic: '/ˈfɒrɪst/', example: 'We walked through the forest.'),
    'rabbit': WordMeaning(word: 'rabbit', meaning: 'خرگوش', partOfSpeech: 'noun', phonetic: '/ˈræbɪt/', example: 'The rabbit jumped over the fence.'),
    'butterfly': WordMeaning(word: 'butterfly', meaning: 'پروانه', partOfSpeech: 'noun', phonetic: '/ˈbʌtəflaɪ/', example: 'A butterfly landed on my hand.'),
    'gentle': WordMeaning(word: 'gentle', meaning: 'مهربان، ملایم', partOfSpeech: 'adjective', phonetic: '/ˈdʒentl/', example: 'He is a gentle person.'),
    'lesson': WordMeaning(word: 'lesson', meaning: 'درس', partOfSpeech: 'noun', phonetic: '/ˈlesn/', example: 'Today\'s lesson is about verbs.'),
    'variable': WordMeaning(word: 'variable', meaning: 'متغیر', partOfSpeech: 'noun', phonetic: '/ˈveəriəbl/', example: 'Store the result in a variable.'),
    'function': WordMeaning(word: 'function', meaning: 'تابع', partOfSpeech: 'noun', phonetic: '/ˈfʌŋkʃn/', example: 'Call the function twice.'),
    'energy': WordMeaning(word: 'energy', meaning: 'انرژی', partOfSpeech: 'noun', phonetic: '/ˈenədʒi/', example: 'Energy cannot be created.'),
    'dragon': WordMeaning(word: 'dragon', meaning: 'اژدها', partOfSpeech: 'noun', phonetic: '/ˈdræɡən/', example: 'The dragon slept in the cave.'),
    'quest': WordMeaning(word: 'quest', meaning: 'ماجراجویی، جست‌وجو', partOfSpeech: 'noun', phonetic: '/kwest/', example: 'He went on a quest for the key.'),
    'dangerous': WordMeaning(word: 'dangerous', meaning: 'خطرناک', partOfSpeech: 'adjective', phonetic: '/ˈdeɪndʒərəs/', example: 'The road is dangerous at night.'),
    'listening': WordMeaning(word: 'listening', meaning: 'گوش دادن', partOfSpeech: 'verb', phonetic: '/ˈlɪsnɪŋ/', example: 'I am listening to music.'),
    'promised': WordMeaning(word: 'promised', meaning: 'قول داد', partOfSpeech: 'verb', phonetic: '/ˈprɒmɪst/', example: 'She promised to call.'),
    'morning': WordMeaning(word: 'morning', meaning: 'صبح', partOfSpeech: 'noun', phonetic: '/ˈmɔːnɪŋ/', example: 'Good morning!'),
  };

  @override
  Future<WordMeaning?> lookup(String word, String language) async {
    await Future<void>.delayed(const Duration(milliseconds: 180));
    return language == 'en' ? _en[word] : null;
  }
}
