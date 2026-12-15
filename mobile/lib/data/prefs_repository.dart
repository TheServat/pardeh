import 'dart:convert';

import '../core/storage/local_store.dart';
import '../domain/entities.dart';

/// Device-level preferences (not tied to an account, kept after sign-out).
class PrefsRepository {
  PrefsRepository(this._store);

  final LocalStore _store;

  static const _subtitleKey = 'prefs:subtitles';
  static const _localeKey = 'prefs:locale';
  static const _themeKey = 'prefs:theme';
  static const _introKey = 'prefs:intro_seen';

  Future<bool> loadIntroSeen() async => await _store.read(_introKey) == '1';

  Future<void> saveIntroSeen() => _store.write(_introKey, '1');

  Future<SubtitlePrefs> loadSubtitles() async {
    final raw = await _store.read(_subtitleKey);
    if (raw == null) return const SubtitlePrefs();
    try {
      return SubtitlePrefs.fromJson(jsonDecode(raw));
    } on FormatException {
      return const SubtitlePrefs();
    }
  }

  Future<void> saveSubtitles(SubtitlePrefs p) => _store.write(_subtitleKey, jsonEncode(p.toJson()));

  /// `fa` (default) or `en`.
  Future<String> loadLocale() async {
    final v = await _store.read(_localeKey);
    return v == 'en' ? 'en' : 'fa';
  }

  Future<void> saveLocale(String code) => _store.write(_localeKey, code == 'en' ? 'en' : 'fa');

  /// `system` (default), `light` or `dark`.
  Future<String> loadTheme() async {
    final v = await _store.read(_themeKey);
    return v == 'light' || v == 'dark' ? v! : 'system';
  }

  Future<void> saveTheme(String mode) => _store.write(_themeKey, mode);
}
