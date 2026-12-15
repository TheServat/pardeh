import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../core/storage/token_store.dart';
import 'demo_social.dart';

/// Demo mode (build with `--dart-define=OLY_DEMO=true`): the app runs against canned Hub answers so its screens can
/// be seen without an account or a server. `main.dart` only wires this in when the compile-time flag is set, so release
/// builds never contain a way around sign-in (the code is tree-shaken out when the constant is false).
const bool demoMode = bool.fromEnvironment('OLY_DEMO');

/// A signed-in token store that never touches the device keystore.
class DemoTokenStore implements TokenStore {
  String? _device = 'demo-device-0001';

  @override
  Future<String?> readToken() async => 'demo';
  @override
  Future<void> writeToken(String token) async {}
  @override
  Future<void> clearToken() async {}
  @override
  Future<String?> readDeviceId() async => _device;
  @override
  Future<void> writeDeviceId(String id) async => _device = id;
}

class _DemoVideo {
  const _DemoVideo(this.id, this.title, this.channel, this.duration, this.position, this.lines);
  final String id;
  final String title;
  final String channel;
  final int duration;
  final double position;
  final List<(String, String)> lines; // (English, Persian)
}

const List<_DemoVideo> _videos = [
  _DemoVideo('aqz-KE-bpKQ', 'Big Buck Bunny', 'Blender', 635, 120, [
    ('Every morning the forest wakes up slowly.', 'هر صبح جنگل آرام‌آرام بیدار می‌شود.'),
    ('A big rabbit steps out to feel the sun.', 'یک خرگوش بزرگ بیرون می‌آید تا آفتاب را حس کند.'),
    ('He watches a butterfly land on a flower.', 'او پروانه‌ای را تماشا می‌کند که روی گلی می‌نشیند.'),
    ('But three small troublemakers are watching him.', 'اما سه شرور کوچک او را زیر نظر دارند.'),
    ('They think he is too gentle to fight back.', 'فکر می‌کنند او آن‌قدر مهربان است که مقابله نمی‌کند.'),
    ('They are about to learn a lesson.', 'به‌زودی درسی یاد می‌گیرند.'),
  ]),
  _DemoVideo('eRsGyueVLvQ', 'Sintel', 'Blender', 888, 0, [
    ('I am looking for a dragon.', 'دنبال یک اژدها می‌گردم.'),
    ('A small one, with a wounded wing.', 'یک اژدهای کوچک، با بالی زخمی.'),
    ('That is a dangerous quest for a lonely traveler.', 'این سفر برای یک مسافر تنها خطرناک است.'),
    ('I have come too far to turn back now.', 'آن‌قدر راه آمده‌ام که دیگر نمی‌توانم برگردم.'),
    ('Then take this, and keep your eyes open.', 'پس این را بگیر و چشمانت را باز نگه دار.'),
    ('The mountains do not forgive mistakes.', 'کوهستان اشتباه را نمی‌بخشد.'),
  ]),
  _DemoVideo('R6MlUcmOul8', 'Tears of Steel', 'Blender', 734, 734, [
    ('We have one chance to fix the past.', 'فقط یک فرصت داریم تا گذشته را درست کنیم.'),
    ('You never listened to me.', 'تو هیچ‌وقت به حرف من گوش ندادی.'),
    ('I am listening now.', 'حالا دارم گوش می‌دهم.'),
    ('Then remember what we promised each other.', 'پس قولی را که به هم دادیم به یاد بیاور.'),
    ('The robots are coming through the bridge.', 'ربات‌ها دارند از روی پل می‌آیند.'),
    ('Hold the line until the signal is ready.', 'تا آماده شدن علامت مقاومت کنید.'),
  ]),
];

String _ts(double s) {
  final h = (s ~/ 3600).toString().padLeft(2, '0');
  final m = ((s % 3600) ~/ 60).toString().padLeft(2, '0');
  final sec = (s % 60).toStringAsFixed(3).padLeft(6, '0');
  return '$h:$m:$sec';
}

String _vtt(_DemoVideo v, bool persian) {
  final b = StringBuffer('WEBVTT\n\n');
  // Repeat the lines across the whole video so subtitles show wherever playback starts.
  var t = 1.0;
  var i = 0;
  while (t < v.duration - 4) {
    final (en, fa) = v.lines[i % v.lines.length];
    b.write('${_ts(t)} --> ${_ts(t + 3.6)}\n${persian ? fa : en}\n\n');
    t += 4.0;
    i++;
  }
  return b.toString();
}

Map<String, dynamic> _item(_DemoVideo v) => {
      'yt_id': v.id,
      'updated_at': '2026-12-14T10:00:00Z',
      'video': {
        'title': v.title,
        'channel': v.channel,
        'duration_s': v.duration,
        'position_s': v.position,
        'watched': v.position >= v.duration,
        'languages': ['en', 'fa'],
        'thumbnail_url': 'https://i.ytimg.com/vi/${v.id}/hqdefault.jpg',
        'active': {'en': 'demo-en', 'fa': 'demo-fa'},
      },
      'tracks': [
        {'lang': 'en', 'track_id': 'demo-en', 'hlc': null},
        {'lang': 'fa', 'track_id': 'demo-fa', 'hlc': null},
      ],
    };

/// Answers the Hub API with canned data. Anything it does not know gets 404, like a real server would.
class DemoHubClient extends http.BaseClient {
  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    await Future<void>.delayed(const Duration(milliseconds: 250)); // feel like a network
    final path = request.url.path;
    final body = request is http.Request ? request.body : '';

    if (path.endsWith('/me')) return _json({'id': 1, 'name': 'کاربر نمایشی', 'email': 'demo@pisheyar.com'});
    if (path.endsWith('/me/logout')) return _json({});
    if (path.endsWith('/me/library')) return _json({'items': [for (final v in _videos) _item(v)], 'cursor': 1, 'has_more': false});
    if (path.contains('/me/library/videos/')) {
      final seg = request.url.pathSegments;
      final i = seg.indexOf('videos');
      final v = _videos.where((v) => i >= 0 && seg.length > i + 1 && v.id == seg[i + 1]).firstOrNull;
      if (v == null) return _status(404);
      return _text(_vtt(v, path.contains('/tracks/fa/')), 'text/vtt');
    }
    if (path.contains('/tracks/') && path.endsWith('/content')) {
      final seg = request.url.pathSegments;
      final vtt = demoTrackVtt(seg[seg.indexOf('tracks') + 1]);
      if (vtt != null) return _text(vtt, 'text/vtt');
    }
    if (path.endsWith('/sync/pull')) return _json({'changes': [], 'cursor': 0, 'has_more': false});
    if (path.endsWith('/sync/push')) {
      final ids = <Map<String, String>>[];
      try {
        final j = jsonDecode(body);
        for (final c in (j is Map && j['changes'] is List ? j['changes'] as List : const [])) {
          if (c is Map && c['record_id'] is String) ids.add({'record_id': c['record_id'] as String});
        }
      } catch (_) {}
      return _json({'accepted': ids, 'rejected': []});
    }
    if (path.endsWith('/lookup')) return _json({'matches': []});
    return _status(404);
  }

  http.StreamedResponse _json(Object o) => _text(jsonEncode(o), 'application/json');

  http.StreamedResponse _text(String s, String type) {
    final bytes = utf8.encode(s);
    return http.StreamedResponse(Stream.value(bytes), 200, contentLength: bytes.length, headers: {'content-type': '$type; charset=utf-8'});
  }

  http.StreamedResponse _status(int code) => http.StreamedResponse(const Stream.empty(), code, headers: {'content-type': 'application/json'});
}
