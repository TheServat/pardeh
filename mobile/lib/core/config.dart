import 'package:flutter/foundation.dart';

/// Build-time configuration. The server list mirrors `backend/pardeh/brand.py` SERVERS: the primary host sits behind
/// Cloudflare, the fallback points straight at the origin and serves the API only.
class AppConfig {
  const AppConfig._();

  static const List<String> servers = ['https://pisheyar.com', 'https://pisheyar.yaadestan.ir'];

  /// Development override, only through `--dart-define=OLY_API_BASE=https://host`. Never read from user input at runtime.
  static const String _devBase = String.fromEnvironment('OLY_API_BASE');

  static const String appVersion = '1.0.0';

  /// Server bases in the order they are tried. A dev override replaces the list entirely.
  static List<Uri> get bases => resolveBases(_devBase);

  /// Pure so tests can cover it. Plain http is accepted for an override only in debug builds.
  static List<Uri> resolveBases(String devBase, {bool allowInsecure = kDebugMode}) {
    if (devBase.isNotEmpty) {
      final uri = Uri.tryParse(devBase);
      final ok = uri != null && uri.hasAuthority && (uri.scheme == 'https' || (allowInsecure && uri.scheme == 'http'));
      if (!ok) {
        throw StateError('OLY_API_BASE must be an https URL');
      }
      return [uri];
    }
    return servers.map(Uri.parse).toList(growable: false);
  }

  /// Hosts the app may open in the system browser for sign-in (the Hub's `verification_uri`).
  static Set<String> get trustedHosts => {for (final b in bases) b.host, 'pisheyar.com'};
}
