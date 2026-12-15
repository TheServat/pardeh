import 'dart:convert';

import '../core/net/api_exception.dart';
import '../core/net/cancel_token.dart';
import '../core/storage/local_store.dart';
import '../domain/entities.dart';
import '../domain/vtt_parser.dart';
import 'hub_api.dart';

/// Subtitles of one video. Cue lists are parsed once and saved per track. An own track is downloaded again only when its
/// library `hlc` changed; a community track (no stamp) is reused for [freshFor]. A stale copy is refreshed in the
/// foreground with a short timeout and kept as the answer when that fails, so subtitles work offline once fetched.
class SubtitlesRepository {
  SubtitlesRepository(this._api, this._store, {DateTime Function()? now}) : _now = now ?? DateTime.now;

  final HubApi _api;
  final LocalStore _store;
  final DateTime Function() _now;

  static const Duration freshFor = Duration(hours: 6);

  /// English and Persian cues for the given tracks. A plain `fa` track beats a machine-translated `fa-yt`.
  Future<SubtitleSet> load(List<TrackRef> tracks, {CancelToken? cancel}) async {
    final en = _pick(tracks, 'en');
    final fa = _pick(tracks, 'fa');
    final results = await Future.wait([
      if (en != null) _cues(en, cancel) else Future.value(const <Cue>[]),
      if (fa != null) _cues(fa, cancel) else Future.value(const <Cue>[]),
    ]);
    final community = [en, fa].any((t) => t?.source == TrackSource.community);
    return SubtitleSet(en: results[0], fa: results[1], fromCommunity: community);
  }

  static TrackRef? _pick(List<TrackRef> tracks, String base) {
    final matching = tracks.where((t) => t.baseLanguage == base).toList();
    if (matching.isEmpty) return null;
    return matching.firstWhere((t) => t.language == base, orElse: () => matching.first);
  }

  String _key(TrackRef t) =>
      t.source == TrackSource.own ? 'acct:sub:v2:own:${t.ytId}:${t.language}:${t.id}' : 'sub:v2:community:${t.id}';

  bool _isFresh(TrackRef t, DateTime at, String? savedHlc) =>
      t.hlc != null ? savedHlc == t.hlc : _now().difference(at) < freshFor;

  Future<List<Cue>> _cues(TrackRef track, CancelToken? cancel) async {
    final saved = await _readSaved(track);
    if (saved != null && _isFresh(track, saved.at, saved.hlc)) return saved.cues;
    try {
      final vtt = await _api.trackContent(track, quick: saved != null, cancel: cancel);
      final cues = parseVtt(vtt);
      await _store.write(_key(track), jsonEncode({'at': _now().toIso8601String(), 'hlc': track.hlc, 'cues': [for (final c in cues) c.toJson()]}));
      return cues;
    } on ApiException catch (e) {
      if (saved != null && e.kind != ApiErrorKind.cancelled && e.kind != ApiErrorKind.unauthorized) return saved.cues;
      rethrow;
    }
  }

  Future<({DateTime at, String? hlc, List<Cue> cues})?> _readSaved(TrackRef t) async {
    final raw = await _store.read(_key(t));
    if (raw == null) return null;
    try {
      final j = jsonDecode(raw);
      final at = DateTime.tryParse('${j['at']}');
      if (at == null || j['cues'] is! List) return null;
      return (at: at, hlc: j['hlc'] as String?, cues: [for (final c in j['cues'] as List) ?Cue.fromJson(c)]);
    } on Object {
      return null;
    }
  }

  /// Community tracks for a YouTube video, or an empty list when the Hub has none.
  Future<List<TrackRef>> communityTracks(String youtubeId, {CancelToken? cancel}) async {
    final hubId = await _api.lookupHubVideo(youtubeId, cancel: cancel);
    if (hubId == null) return const [];
    return _api.communityTracks(hubId, cancel: cancel);
  }
}
