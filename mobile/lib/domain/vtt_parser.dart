import 'entities.dart';

/// Parses WebVTT into sorted cues. Lenient on layout, strict on bounds: at most [maxCues] cues, and malformed blocks
/// are skipped rather than failing the whole file. Cue settings, NOTE/STYLE blocks and inline tags are dropped.
List<Cue> parseVtt(String source, {int maxCues = 20000}) {
  final text = source.replaceAll('\r\n', '\n').replaceAll('\r', '\n').replaceFirst('\uFEFF', '');
  final cues = <Cue>[];
  for (final block in text.split(RegExp(r'\n{2,}'))) {
    if (cues.length >= maxCues) break;
    final lines = block.split('\n').where((l) => l.isNotEmpty).toList();
    final timeIdx = lines.indexWhere((l) => l.contains('-->'));
    if (timeIdx < 0 || timeIdx > 1) continue; // WEBVTT header, NOTE, STYLE or a stray block
    final range = _parseRange(lines[timeIdx]);
    if (range == null) continue;
    final body = lines.sublist(timeIdx + 1).map(_stripTags).join('\n').trim();
    if (body.isEmpty) continue;
    cues.add(Cue(range.$1, range.$2, body));
  }
  cues.sort((a, b) => a.startMs.compareTo(b.startMs));
  return cues;
}

final RegExp _time = RegExp(r'^(?:(\d{1,3}):)?(\d{1,2}):(\d{2})[.,](\d{1,3})$');

(int, int)? _parseRange(String line) {
  final parts = line.split('-->');
  if (parts.length != 2) return null;
  final start = _parseTime(parts[0].trim());
  final end = _parseTime(parts[1].trim().split(RegExp(r'\s+')).first);
  if (start == null || end == null || end <= start) return null;
  return (start, end);
}

int? _parseTime(String s) {
  final m = _time.firstMatch(s);
  if (m == null) return null;
  final h = int.parse(m.group(1) ?? '0');
  final min = int.parse(m.group(2)!);
  final sec = int.parse(m.group(3)!);
  final ms = int.parse(m.group(4)!.padRight(3, '0'));
  return ((h * 60 + min) * 60 + sec) * 1000 + ms;
}

final RegExp _tag = RegExp(r'<[^>]*>');

String _stripTags(String line) => line
    .replaceAll(_tag, '')
    .replaceAll('&amp;', '&')
    .replaceAll('&lt;', '<')
    .replaceAll('&gt;', '>')
    .replaceAll('&nbsp;', ' ')
    .trim();
