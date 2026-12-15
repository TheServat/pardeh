import 'dart:async';

import 'package:uuid/uuid.dart';

import '../core/net/api_exception.dart';
import '../core/net/cancel_token.dart';
import '../core/storage/local_store.dart';
import '../domain/position_book.dart';
import 'hub_api.dart';
import 'hub_models.dart';

/// Playback positions, mirrored locally and synced through the Hub sync protocol (`positions` collection) so the
/// desktop app sees where the phone stopped, and the other way round.
///
/// Concurrency: `sync` is single-flight (a second call joins the running one); local saves never wait for the network;
/// a record edited during a push stays dirty; a push that died mid-flight is retried with the same idempotency key.
class PositionSync {
  PositionSync({
    required this._api,
    required this._store,
    required this._deviceId,
    int Function()? nowMs,
    Uuid? uuid,
    this.storeKey = 'acct:sync:book',
  })  : _nowMs = nowMs ?? (() => DateTime.now().millisecondsSinceEpoch),
        _uuid = uuid ?? const Uuid();

  final HubApi _api;
  final LocalStore _store;
  final Future<String> Function() _deviceId;
  final int Function() _nowMs;
  final Uuid _uuid;
  final String storeKey;

  PositionBook _book = PositionBook();

  /// False after sign-out until the next `load`: a late save from a closing screen must not leak into the next account.
  bool _enabled = true;
  Future<void>? _inFlight;
  Future<void> _saveChain = Future.value();
  final StreamController<Map<String, PositionRecord>> _changes = StreamController.broadcast();

  static const int _batchSize = 200;
  static const int _maxPullPages = 50;

  /// Fires with the full map whenever remote data replaced a local record.
  Stream<Map<String, PositionRecord>> get changes => _changes.stream;

  Map<String, PositionRecord> get positions => Map.unmodifiable(_book.records);

  Future<void> load() async {
    _book = PositionBook.decode(await _store.read(storeKey));
    _enabled = true;
  }

  PositionRecord? positionFor(String videoRef) => _book.records[videoRef];

  /// Stable record id per video so every device addresses the same record: UUID v5 of the natural key.
  String _recordId(String videoRef) => _uuid.v5(Namespace.url.value, 'oly:positions:$videoRef');

  /// Saves a position locally (durable before it returns). Does not touch the network.
  Future<void> save({required String videoRef, required double positionS, required bool watched, double? durationS}) async {
    if (!_enabled) return;
    final device = await _deviceId();
    _book.recordLocal(videoRef: videoRef, positionS: positionS, watched: watched, durationS: durationS, deviceId: device, nowMs: _nowMs(), newRecordId: _recordId);
    await _persist();
  }

  /// Pulls remote changes, then pushes local ones. Single-flight; throws the first [ApiException] (the caller decides
  /// whether to show it: a failed background sync is not worth an error banner).
  Future<void> sync({CancelToken? cancel}) => !_enabled ? Future.value() : _inFlight ??= _run(cancel).whenComplete(() => _inFlight = null);

  Future<void> _run(CancelToken? cancel) async {
    await _pull(cancel);
    await _push(cancel);
  }

  Future<void> _pull(CancelToken? cancel) async {
    var since = _book.cursor;
    for (var page = 0; page < _maxPullPages; page++) {
      final p = await _api.syncPull(since, cancel: cancel);
      if (p.fullResync && since != 0) {
        since = 0; // cursor older than compaction: start over and merge (merge is idempotent)
        _book.cursor = 0;
        continue;
      }
      var changed = false;
      for (final r in p.positions) {
        changed |= _book.applyRemote(
          PositionRecord(videoRef: r.videoRef, positionS: r.positionS, watched: r.watched, durationS: r.durationS, hlc: r.hlc, deviceId: r.deviceId, recordId: r.recordId),
          nowMs: _nowMs(),
        );
      }
      // Only ever move the cursor forward; a stale page must not rewind it.
      if (p.cursor > _book.cursor) _book.cursor = p.cursor;
      since = _book.cursor;
      await _persist();
      if (changed && !_changes.isClosed) _changes.add(positions);
      if (!p.hasMore) return;
    }
  }

  Future<void> _push(CancelToken? cancel) async {
    final device = await _deviceId();
    while (true) {
      final batch = _book.dirtyBatch(_batchSize);
      if (batch.isEmpty) return;
      final ids = {for (final r in batch) r.recordId};
      // Reuse the key of an interrupted identical batch, otherwise start a new one.
      final reuse = _book.pendingBatchKey != null && _setEquals(_book.pendingBatch, ids);
      final key = reuse ? _book.pendingBatchKey! : _uuid.v4();
      _book.pendingBatchKey = key;
      _book.pendingBatch = ids;
      await _persist();
      final SyncPushResult result;
      try {
        result = await _api.syncPush(
          device,
          [
            for (final r in batch)
              PushChange(recordId: r.recordId, hlc: r.hlc, data: {'video_ref': r.videoRef, 'position_s': r.positionS, 'watched': r.watched, 'duration_s': ?r.durationS}),
          ],
          key,
          cancel: cancel,
        );
      } on ApiException catch (e) {
        // 422 means the batch itself is unacceptable: forget the key so a corrected batch is not replayed.
        if (e.status == 422 || e.status == 400) {
          _book.pendingBatchKey = null;
          await _persist();
        }
        rethrow;
      }
      for (final r in batch) {
        // Accepted, or refused as stale/invalid (a newer remote value exists or the record can never be accepted):
        // either way retrying the same stamp is pointless.
        if (result.accepted.contains(r.recordId) || result.rejected.containsKey(r.recordId)) _book.markPushed(r.recordId, r.hlc);
      }
      _book.pendingBatchKey = null;
      _book.pendingBatch = {};
      await _persist();
      if (batch.every((r) => _book.records[r.videoRef]?.dirty ?? false)) return; // nothing was cleared: avoid a hot loop
    }
  }

  static bool _setEquals(Set<String> a, Set<String> b) => a.length == b.length && a.containsAll(b);

  /// Serialised so two overlapping writes can never land out of order.
  Future<void> _persist() {
    final snapshot = _book.encode();
    _saveChain = _saveChain.catchError((_) {}).then((_) => _store.write(storeKey, snapshot));
    return _saveChain;
  }

  Future<void> clear() async {
    _enabled = false;
    _book = PositionBook();
    await _store.delete(storeKey);
  }

  void dispose() => _changes.close();
}
