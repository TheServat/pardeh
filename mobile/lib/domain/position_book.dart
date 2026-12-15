import 'dart:convert';

import 'hlc.dart';

/// One playback position, the local mirror of a sync `positions` record.
class PositionRecord {
  const PositionRecord({
    required this.videoRef,
    required this.positionS,
    required this.watched,
    required this.hlc,
    required this.deviceId,
    required this.recordId,
    this.durationS,
    this.dirty = false,
  });

  final String videoRef;
  final double positionS;
  final bool watched;
  final double? durationS;
  final String hlc;
  final String deviceId;
  final String recordId;

  /// True while the change has not been accepted by the Hub.
  final bool dirty;

  PositionRecord copyWith({bool? dirty}) => PositionRecord(
        videoRef: videoRef,
        positionS: positionS,
        watched: watched,
        durationS: durationS,
        hlc: hlc,
        deviceId: deviceId,
        recordId: recordId,
        dirty: dirty ?? this.dirty,
      );

  Map<String, Object?> toJson() => {'ref': videoRef, 'pos': positionS, 'w': watched, 'dur': durationS, 'hlc': hlc, 'dev': deviceId, 'rid': recordId, 'dirty': dirty};

  static PositionRecord? fromJson(Object? j) {
    if (j is! Map) return null;
    final ref = j['ref'], pos = j['pos'], hlc = j['hlc'], dev = j['dev'], rid = j['rid'];
    if (ref is! String || pos is! num || hlc is! String || !Hlc.isValid(hlc) || dev is! String || rid is! String) return null;
    return PositionRecord(
      videoRef: ref,
      positionS: pos.toDouble(),
      watched: j['w'] == true,
      durationS: j['dur'] is num ? (j['dur'] as num).toDouble() : null,
      hlc: hlc,
      deviceId: dev,
      recordId: rid,
      dirty: j['dirty'] == true,
    );
  }
}

/// Pure merge logic for positions: last writer wins by (hlc, device), local edits are stamped from a monotonic clock.
/// No I/O, so it is fully unit-testable; `PositionSync` persists it and talks to the Hub.
class PositionBook {
  PositionBook({Map<String, PositionRecord>? records, this.cursor = 0, this.lastHlc, this.pendingBatchKey, this.pendingBatch = const {}})
      : records = records ?? {};

  final Map<String, PositionRecord> records;

  /// Highest `server_seq` pulled.
  int cursor;

  /// Highest stamp seen (own or remote); the next local stamp is strictly greater.
  String? lastHlc;

  /// Idempotency key and record ids of a push that was sent but whose answer was not seen. The same key is reused for
  /// the retry so the Hub never applies it twice.
  String? pendingBatchKey;
  Set<String> pendingBatch;

  /// Records a local change and returns it (dirty, newest stamp).
  PositionRecord recordLocal({
    required String videoRef,
    required double positionS,
    required bool watched,
    required double? durationS,
    required String deviceId,
    required int nowMs,
    required String Function(String videoRef) newRecordId,
  }) {
    final hlc = Hlc.next(lastHlc, nowMs);
    lastHlc = hlc;
    final existing = records[videoRef];
    final rec = PositionRecord(
      videoRef: videoRef,
      positionS: positionS,
      watched: watched,
      durationS: durationS ?? existing?.durationS,
      hlc: hlc,
      deviceId: deviceId,
      recordId: existing?.recordId ?? newRecordId(videoRef),
      dirty: true,
    );
    records[videoRef] = rec;
    return rec;
  }

  /// Merges a record pulled from the Hub. Returns true when it replaced the local one. A remote stamp more than a day
  /// ahead of [nowMs] is ignored for the clock so one bad device cannot push every later stamp into the future.
  bool applyRemote(PositionRecord remote, {required int nowMs}) {
    if (Hlc.wallMs(remote.hlc) <= nowMs + 86400000 && (lastHlc == null || remote.hlc.compareTo(lastHlc!) > 0)) lastHlc = remote.hlc;
    final local = records[remote.videoRef];
    if (local == null) {
      records[remote.videoRef] = remote;
      return true;
    }
    if (Hlc.wins(remote.hlc, remote.deviceId, local.hlc, local.deviceId)) {
      records[remote.videoRef] = remote;
      return true;
    }
    // Same video seen under another record id: keep ours; the Hub resolves by hlc on its side.
    return false;
  }

  List<PositionRecord> dirtyBatch(int max) => [for (final r in records.values) if (r.dirty) r].take(max).toList();

  /// Clears the dirty flag only if the record was not edited again while the push was in flight.
  void markPushed(String recordId, String hlc) {
    for (final e in records.entries) {
      if (e.value.recordId == recordId && e.value.hlc == hlc) records[e.key] = e.value.copyWith(dirty: false);
    }
  }

  String encode() => jsonEncode({
        'cursor': cursor,
        'last': lastHlc,
        'key': pendingBatchKey,
        'batch': pendingBatch.toList(),
        'records': [for (final r in records.values) r.toJson()],
      });

  static PositionBook decode(String? raw) {
    if (raw == null) return PositionBook();
    try {
      final j = jsonDecode(raw);
      if (j is! Map) return PositionBook();
      final recs = <String, PositionRecord>{};
      for (final r in (j['records'] is List ? j['records'] as List : const [])) {
        final rec = PositionRecord.fromJson(r);
        if (rec != null) recs[rec.videoRef] = rec;
      }
      return PositionBook(
        records: recs,
        cursor: j['cursor'] is int ? j['cursor'] as int : 0,
        lastHlc: j['last'] is String && Hlc.isValid(j['last'] as String) ? j['last'] as String : null,
        pendingBatchKey: j['key'] as String?,
        pendingBatch: {for (final b in (j['batch'] is List ? j['batch'] as List : const [])) if (b is String) b},
      );
    } on Object {
      return PositionBook();
    }
  }
}
