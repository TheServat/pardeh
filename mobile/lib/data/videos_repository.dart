import 'dart:convert';

import '../core/net/api_exception.dart';
import '../core/net/cancel_token.dart';
import '../core/storage/local_store.dart';
import '../domain/entities.dart';
import 'hub_api.dart';
import 'hub_models.dart';

/// "My videos". The Hub exposes the private library as a changelog (`GET /me/library?since=`), so this keeps a local
/// copy of it (items by YouTube id plus the cursor) and pulls only what changed. The copy is what the screen shows when
/// the network fails, so the list works offline once fetched.
class VideosRepository {
  VideosRepository(this._api, this._store, {DateTime Function()? now}) : _now = now ?? DateTime.now;

  final HubApi _api;
  final LocalStore _store;
  final DateTime Function() _now;

  static const cacheKey = 'acct:library:v1';
  static const int _maxPages = 100;

  /// Pulls changes and returns the merged list. A network or server failure falls back to the saved copy (flagged
  /// `fromCache`); a 401 and a cancel always propagate, and with nothing saved the original error does too.
  Future<VideoList> load({CancelToken? cancel}) async {
    final saved = await _readState();
    var state = saved ?? _State();
    try {
      var since = state.cursor;
      for (var page = 0; page < _maxPages; page++) {
        final p = await _api.library(since: since, cancel: cancel);
        if (p.fullResync && since != 0) {
          state = _State(); // cursor older than tombstone compaction: drop the copy and pull again from 0
          since = 0;
          continue;
        }
        for (final item in p.items) {
          if (item.deleted) {
            state.items.remove(item.ytId);
          } else if (item.summary != null) {
            state.items[item.ytId] = item.raw;
          }
        }
        // The cursor only moves forward, so a stale page can never rewind it.
        if (p.cursor > state.cursor) state.cursor = p.cursor;
        since = state.cursor;
        state.fetchedAt = _now();
        await _writeState(state); // per page: an interrupted pull resumes where it stopped
        if (!p.hasMore) break;
      }
      return _toList(state, fromCache: false);
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.unauthorized || e.kind == ApiErrorKind.cancelled || saved == null) rethrow;
      return _toList(saved, fromCache: true);
    }
  }

  /// The saved list without touching the network.
  Future<VideoList?> readCached() async {
    final s = await _readState();
    return s == null ? null : _toList(s, fromCache: true);
  }

  VideoList _toList(_State s, {required bool fromCache}) {
    final videos = [for (final raw in s.items.values) parseLibraryItem(raw)?.summary].nonNulls.toList()
      ..sort((a, b) => (b.updatedAt ?? DateTime.fromMillisecondsSinceEpoch(0)).compareTo(a.updatedAt ?? DateTime.fromMillisecondsSinceEpoch(0)));
    return VideoList(videos, fromCache: fromCache, fetchedAt: s.fetchedAt);
  }

  Future<_State?> _readState() async {
    final raw = await _store.read(cacheKey);
    if (raw == null) return null;
    try {
      final j = jsonDecode(raw);
      if (j is! Map || j['items'] is! Map) return null;
      return _State()
        ..cursor = j['cursor'] is int ? j['cursor'] as int : 0
        ..fetchedAt = DateTime.tryParse('${j['at']}')
        ..items.addAll({for (final e in (j['items'] as Map).entries) if (e.key is String && e.value is Map<String, dynamic>) e.key as String: e.value as Map<String, dynamic>});
    } on FormatException {
      return null;
    }
  }

  Future<void> _writeState(_State s) => _store.write(cacheKey, jsonEncode({'cursor': s.cursor, 'at': s.fetchedAt?.toIso8601String(), 'items': s.items}));
}

class _State {
  int cursor = 0;
  DateTime? fetchedAt;
  final Map<String, Map<String, dynamic>> items = {};
}
