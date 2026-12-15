import '../core/net/api_exception.dart';
import '../domain/entities.dart';

/// JSON to domain parsing for every Hub payload the app reads. This file and `hub_api.dart` are the only places that
/// know wire shapes, so a server change is a change here. Everything from the network is treated as untrusted:
/// types are checked, strings are bounded and malformed list items are skipped.
const ApiException _invalid = ApiException(ApiErrorKind.invalid);

final RegExp _langCode = RegExp(r'^[A-Za-z]{2,3}([-_][A-Za-z0-9]{2,8})?$');

String? _str(Object? v, {int max = 300}) {
  if (v is! String) return null;
  final t = v.trim();
  return t.isEmpty ? null : (t.length > max ? t.substring(0, max) : t);
}

double _num(Object? v, {double min = 0, double max = 1e7}) => v is num && v.isFinite ? v.toDouble().clamp(min, max).toDouble() : 0;

Uri? _httpsUri(Object? v) {
  final s = _str(v, max: 1000);
  final u = s == null ? null : Uri.tryParse(s);
  return u != null && u.scheme == 'https' && u.hasAuthority ? u : null;
}

/// Official YouTube thumbnail location for a video id (thumbnails are not video content).
String youtubeThumbnail(String id) => 'https://i.ytimg.com/vi/$id/hqdefault.jpg';

/// Community track (`GET /videos/{id}` `tracks[]`).
TrackRef? parseTrackRef(Object? j, {TrackSource source = TrackSource.community}) {
  if (j is! Map) return null;
  final id = j['id'];
  final idText = id is int ? '$id' : _str(id, max: 64);
  final lang = _str(j['language'] ?? j['lang'], max: 12);
  final kind = _str(j['kind'], max: 20);
  if (idText == null || lang == null || !_langCode.hasMatch(lang)) return null;
  if (kind != null && kind != 'subtitle') return null;
  return TrackRef(id: idText, language: lang.toLowerCase(), source: source);
}

final RegExp _ytId = RegExp(r'^[A-Za-z0-9_-]{11}$');
final RegExp _trackId = RegExp(r'^[A-Za-z0-9._-]{1,40}$');
const Set<String> _thumbnailHosts = {'i.ytimg.com', 'img.youtube.com'};

/// One entry of `GET /me/library`. [raw] is the validated JSON kept in the local copy of the library.
class LibraryItem {
  const LibraryItem({required this.ytId, required this.deleted, required this.summary, required this.raw});

  final String ytId;
  final bool deleted;
  final VideoSummary? summary;
  final Map<String, dynamic> raw;
}

/// Parses one library item. Returns null for anything that is not a playable YouTube video. Tombstones keep only the id.
LibraryItem? parseLibraryItem(Object? j) {
  if (j is! Map<String, dynamic>) return null;
  final id = _str(j['yt_id'], max: 20);
  if (id == null || !_ytId.hasMatch(id)) return null;
  if (j['deleted'] == true) return LibraryItem(ytId: id, deleted: true, summary: null, raw: {'yt_id': id, 'deleted': true});
  final video = j['video'];
  if (video is! Map) return null;

  final active = video['active'] is Map ? video['active'] as Map : const {};
  // One track per language: the one the user made active on the desktop, else the first live one.
  final byLang = <String, List<Map>>{};
  for (final t in (j['tracks'] is List ? j['tracks'] as List : const [])) {
    if (t is! Map || t['deleted'] == true) continue;
    final lang = _str(t['lang'], max: 12)?.toLowerCase();
    final tid = _str(t['track_id'], max: 40);
    if (lang == null || tid == null || !_langCode.hasMatch(lang) || !_trackId.hasMatch(tid)) continue;
    (byLang[lang] ??= []).add(t);
  }
  final tracks = <TrackRef>[];
  byLang.forEach((lang, list) {
    final wanted = active[lang];
    final t = list.firstWhere((e) => e['track_id'] == wanted, orElse: () => list.first);
    final hlc = t['hlc'];
    tracks.add(TrackRef(id: t['track_id'] as String, language: lang, ytId: id, hlc: hlc is String ? hlc : null));
  });

  final langs = <String>{
    for (final l in (video['languages'] is List ? video['languages'] as List : const [])) ?_str(l, max: 12),
    for (final t in tracks) t.language,
  }.toList();
  final thumb = _httpsUri(video['thumbnail_url']);
  final updated = _str(j['updated_at'], max: 40);
  final summary = VideoSummary(
    ref: 'yt:$id',
    youtubeId: id,
    title: _str(video['title']) ?? id, // a stub written before the desktop sent metadata shows its id
    channel: _str(video['channel'], max: 120),
    durationS: _num(video['duration_s']),
    thumbnailUrl: thumb != null && _thumbnailHosts.contains(thumb.host) ? thumb.toString() : youtubeThumbnail(id),
    languages: langs,
    tracks: tracks,
    positionS: _num(video['position_s']),
    watched: video['watched'] == true,
    updatedAt: updated == null ? null : DateTime.tryParse(updated),
  );
  return LibraryItem(ytId: id, deleted: false, summary: summary, raw: j);
}

/// One page of `GET /me/library`.
class LibraryPage {
  const LibraryPage({required this.items, required this.cursor, required this.hasMore, required this.fullResync});

  final List<LibraryItem> items;
  final int cursor;
  final bool hasMore;
  final bool fullResync;
}

LibraryPage parseLibraryPage(Map<String, dynamic> j) {
  final raw = j['items'];
  final cursor = j['cursor'];
  if (raw is! List || cursor is! int) throw _invalid;
  return LibraryPage(items: [for (final i in raw) ?parseLibraryItem(i)], cursor: cursor, hasMore: j['has_more'] == true, fullResync: j['full_resync_required'] == true);
}

/// `POST /device/code` response. The verification URI must be https (or the dev override) on a trusted host.
DeviceCode parseDeviceCode(Map<String, dynamic> j, {required bool Function(Uri) isTrusted}) {
  final device = _str(j['device_code'], max: 200);
  final user = _str(j['user_code'], max: 20);
  final uri = Uri.tryParse(_str(j['verification_uri'], max: 500) ?? '');
  final expires = j['expires_in'];
  final interval = j['interval'];
  if (device == null || user == null || uri == null || !isTrusted(uri) || expires is! int || interval is! int) throw _invalid;
  return DeviceCode(
    deviceCode: device,
    userCode: user,
    verificationUri: uri,
    expiresIn: Duration(seconds: expires.clamp(30, 1800)),
    interval: Duration(seconds: interval.clamp(2, 30)),
  );
}

AuthUser parseUser(Map<String, dynamic> j) {
  final id = j['id'];
  final name = _str(j['name'], max: 120);
  if (id is! int || name == null) throw _invalid;
  return AuthUser(id: id, name: name, email: _str(j['email'], max: 200));
}

/// A position record from `sync/pull`.
class RemotePosition {
  const RemotePosition({required this.recordId, required this.videoRef, required this.positionS, required this.watched, required this.durationS, required this.hlc, required this.deviceId});

  final String recordId;
  final String videoRef;
  final double positionS;
  final bool watched;
  final double? durationS;
  final String hlc;
  final String deviceId;
}

class SyncPullPage {
  const SyncPullPage({required this.positions, required this.cursor, required this.hasMore, required this.fullResync});

  final List<RemotePosition> positions;
  final int cursor;
  final bool hasMore;
  final bool fullResync;
}

SyncPullPage parseSyncPull(Map<String, dynamic> j, RegExp hlcPattern) {
  final changes = j['changes'];
  final cursor = j['cursor'];
  if (changes is! List || cursor is! int) throw _invalid;
  final out = <RemotePosition>[];
  for (final c in changes) {
    if (c is! Map || c['collection'] != 'positions' || c['deleted'] == true) continue;
    final data = c['data'];
    final hlc = c['hlc'];
    final rid = _str(c['record_id'], max: 64);
    final device = _str(c['device_id'], max: 40);
    if (data is! Map || hlc is! String || !hlcPattern.hasMatch(hlc) || rid == null || device == null) continue;
    final ref = _str(data['video_ref'], max: 300);
    if (ref == null || data['position_s'] is! num) continue;
    out.add(RemotePosition(
      recordId: rid,
      videoRef: ref,
      positionS: _num(data['position_s'], max: 1e6),
      watched: data['watched'] == true,
      durationS: data['duration_s'] is num ? _num(data['duration_s']) : null,
      hlc: hlc,
      deviceId: device,
    ));
  }
  return SyncPullPage(positions: out, cursor: cursor, hasMore: j['has_more'] == true, fullResync: j['full_resync_required'] == true);
}

/// Result of `sync/push`: record ids accepted, and ids refused with the reason.
class SyncPushResult {
  const SyncPushResult(this.accepted, this.rejected);

  final Set<String> accepted;
  final Map<String, String> rejected;
}

SyncPushResult parseSyncPush(Map<String, dynamic> j) {
  final acc = j['accepted'];
  final rej = j['rejected'];
  if (acc is! List || rej is! List) throw _invalid;
  return SyncPushResult(
    {for (final a in acc) if (a is Map && a['record_id'] is String) a['record_id'] as String},
    {for (final r in rej) if (r is Map && r['record_id'] is String) r['record_id'] as String: '${r['reason']}'},
  );
}

/// `POST /lookup` response to the Hub video id of the best match, or null.
int? parseLookupVideoId(Map<String, dynamic> j) {
  final matches = j['matches'];
  if (matches is! List || matches.isEmpty) return null;
  final first = matches.first;
  final video = first is Map ? first['video'] : null;
  final id = video is Map ? video['id'] : null;
  return id is int ? id : null;
}

/// `GET /videos/{id}` to its subtitle tracks (community source).
List<TrackRef> parseCommunityTracks(Map<String, dynamic> j) {
  final tracks = j['tracks'];
  if (tracks is! List) throw _invalid;
  return [for (final t in tracks) ?parseTrackRef(t)];
}
