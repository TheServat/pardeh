import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';

/// Small async key/value store for cached JSON, subtitles and preferences. Values are plain strings.
abstract interface class LocalStore {
  Future<String?> read(String key);
  Future<void> write(String key, String value);
  Future<void> delete(String key);

  /// Removes every key that starts with [prefix] (used on sign-out to drop per-account data).
  Future<void> deletePrefix(String prefix);
}

/// File-backed store. Writes go to a temp file and are renamed, so a crash never leaves a half-written value, and a
/// per-key chain serialises concurrent writers.
class FileLocalStore implements LocalStore {
  FileLocalStore(this._dir);

  final Directory _dir;
  final Map<String, Future<void>> _chains = {};

  // Keys are hashed for the file name; the index file maps names back so prefix deletes work.
  static String _name(String key) => sha1.convert(utf8.encode(key)).toString();

  File _file(String key) => File('${_dir.path}${Platform.pathSeparator}${_name(key)}.json');

  Future<void> _serialise(String key, Future<void> Function() job) {
    final prev = _chains[key] ?? Future<void>.value();
    final next = prev.catchError((_) {}).then((_) => job());
    _chains[key] = next;
    return next.whenComplete(() {
      if (identical(_chains[key], next)) _chains.remove(key);
    });
  }

  @override
  Future<String?> read(String key) async {
    final f = _file(key);
    try {
      if (!await f.exists()) return null;
      final raw = jsonDecode(await f.readAsString());
      return raw is Map<String, dynamic> && raw['k'] == key ? raw['v'] as String? : null;
    } on Object {
      return null; // A corrupt cache entry is treated as a miss.
    }
  }

  @override
  Future<void> write(String key, String value) => _serialise(key, () async {
        await _dir.create(recursive: true);
        final f = _file(key);
        final tmp = File('${f.path}.tmp');
        await tmp.writeAsString(jsonEncode({'k': key, 'v': value}), flush: true);
        await tmp.rename(f.path);
      });

  @override
  Future<void> delete(String key) => _serialise(key, () async {
        final f = _file(key);
        if (await f.exists()) await f.delete();
      });

  @override
  Future<void> deletePrefix(String prefix) async {
    if (!await _dir.exists()) return;
    await for (final e in _dir.list()) {
      if (e is! File || !e.path.endsWith('.json')) continue;
      try {
        final raw = jsonDecode(await e.readAsString());
        if (raw is Map<String, dynamic> && (raw['k'] as String).startsWith(prefix)) await e.delete();
      } on Object {
        await e.delete();
      }
    }
  }
}

/// In-memory store for tests and as a safe fallback.
class MemoryLocalStore implements LocalStore {
  final Map<String, String> data = {};

  @override
  Future<String?> read(String key) async => data[key];

  @override
  Future<void> write(String key, String value) async => data[key] = value;

  @override
  Future<void> delete(String key) async => data.remove(key);

  @override
  Future<void> deletePrefix(String prefix) async => data.removeWhere((k, _) => k.startsWith(prefix));
}
