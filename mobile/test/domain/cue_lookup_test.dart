import 'package:flutter_test/flutter_test.dart';
import 'package:oly_mobile/domain/cue_lookup.dart';
import 'package:oly_mobile/domain/entities.dart';
import 'package:oly_mobile/domain/vtt_parser.dart';

void main() {
  lineNavigationTests();
  const cues = [Cue(1000, 3000, 'a'), Cue(3000, 5000, 'b'), Cue(8000, 9000, 'c')];

  group('findCueIndex', () {
    test('finds the cue containing the time, start inclusive and end exclusive', () {
      expect(findCueIndex(cues, 1000), 0);
      expect(findCueIndex(cues, 2999), 0);
      expect(findCueIndex(cues, 3000), 1);
      expect(findCueIndex(cues, 8500), 2);
    });

    test('returns -1 before the first cue, in gaps and after the last', () {
      expect(findCueIndex(cues, 0), -1);
      expect(findCueIndex(cues, 5000), -1);
      expect(findCueIndex(cues, 6500), -1);
      expect(findCueIndex(cues, 9000), -1);
      expect(findCueIndex(const [], 10), -1);
    });

    test('a long cue still shows while a later short one overlaps and has ended', () {
      const overlapping = [Cue(0, 10000, 'long'), Cue(2000, 3000, 'short')];
      expect(findCueIndex(overlapping, 2500), 1);
      expect(findCueIndex(overlapping, 5000), 0);
    });

    test('is correct on a large list', () {
      final big = [for (var i = 0; i < 50000; i++) Cue(i * 1000, i * 1000 + 800, '$i')];
      expect(cueTextAt(big, 31000 * 1 + 100), '31');
      expect(cueTextAt(big, 31900), isNull);
      expect(cueTextAt(big, 49999 * 1000), '49999');
    });
  });

  group('parseVtt', () {
    test('parses cues, ids, tags, settings and hour timestamps', () {
      const vtt = 'WEBVTT\n\nNOTE hi\n\n1\n00:00:01.500 --> 00:00:03.000 align:start\n<i>Hello</i> &amp; bye\n\n01:00:00.000 --> 01:00:02.000\nLate\n';
      final c = parseVtt(vtt);
      expect(c.length, 2);
      expect(c[0].startMs, 1500);
      expect(c[0].text, 'Hello & bye');
      expect(c[1].startMs, 3600000);
    });

    test('skips malformed blocks, sorts, and caps the number of cues', () {
      const vtt = 'WEBVTT\n\n00:00:05.000 --> 00:00:06.000\nB\n\nbroken --> time\nX\n\n00:00:01.000 --> 00:00:02.000\nA\n\n00:00:09.000 --> 00:00:08.000\nbackwards\n';
      expect(parseVtt(vtt).map((c) => c.text), ['A', 'B']);
      final many = List.generate(10, (i) => '00:00:${(i + 1).toString().padLeft(2, '0')}.000 --> 00:00:${(i + 1).toString().padLeft(2, '0')}.500\nx').join('\n\n');
      expect(parseVtt('WEBVTT\n\n$many', maxCues: 3).length, 3);
    });

    test('handles CRLF and Persian text', () {
      final c = parseVtt('WEBVTT\r\n\r\n00:00:01.000 --> 00:00:02.000\r\nسلام دنیا\r\n');
      expect(c.single.text, 'سلام دنیا');
    });
  });
}

void lineNavigationTests() {
  group('lineSeekTarget', () {
    const cues = [Cue(1000, 3000, 'a'), Cue(4000, 6000, 'b'), Cue(8000, 9000, 'c')];
    test('next goes to the following line, null at the end', () {
      expect(lineSeekTarget(cues, 1500, 1), 4000);
      expect(lineSeekTarget(cues, 3500, 1), 4000);
      expect(lineSeekTarget(cues, 8500, 1), isNull);
    });
    test('previous restarts the current line after 1.2 s, otherwise goes back one', () {
      expect(lineSeekTarget(cues, 5500, -1), 4000);
      expect(lineSeekTarget(cues, 4500, -1), 1000);
      expect(lineSeekTarget(cues, 1100, -1), isNull);
    });
    test('cueAtOrBefore falls back to the last started line in a gap', () {
      expect(cueAtOrBefore(cues, 7000)!.text, 'b');
      expect(cueAtOrBefore(cues, 500), isNull);
    });
  });
}
