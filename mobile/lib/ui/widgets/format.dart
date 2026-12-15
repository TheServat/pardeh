import '../l10n/app_localizations.dart';

const _persianDigits = '۰۱۲۳۴۵۶۷۸۹';

/// Digits of [text] in the script of [locale]: Persian digits for "fa", unchanged otherwise. The one place UI numbers
/// outside the ARB placeholders (which format themselves with the locale) get their digits.
String localizeDigits(String text, String locale) {
  if (!locale.startsWith('fa')) return text;
  return text.replaceAllMapped(RegExp('[0-9]'), (m) => _persianDigits[int.parse(m[0]!)]);
}

/// Human duration such as "1h 5m" or "12 min", localized.
String formatDuration(L10n l, double seconds) {
  final total = (seconds / 60).round();
  if (total <= 0) return l.durationMin(1);
  final h = total ~/ 60;
  final m = total % 60;
  return h > 0 ? l.durationHm(h, m) : l.durationMin(m);
}

/// "12:05" or "1:02:05" for a clock, in the digits of [l]'s locale.
String formatClock(L10n l, int ms) {
  final s = ms ~/ 1000;
  final h = s ~/ 3600;
  final m = (s % 3600) ~/ 60;
  final sec = s % 60;
  String two(int n) => n.toString().padLeft(2, '0');
  return localizeDigits(h > 0 ? '$h:${two(m)}:${two(sec)}' : '$m:${two(sec)}', l.localeName);
}

/// Compact count: 1.2k, 3.4M, in the digits of [l]'s locale.
String compactCount(L10n l, int n) => localizeDigits(n >= 1000000 ? '${(n / 1000000).toStringAsFixed(1)}M' : (n >= 1000 ? '${(n / 1000).toStringAsFixed(1)}k' : '$n'), l.localeName);
