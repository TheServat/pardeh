import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:oly_mobile/core/storage/local_store.dart';
import 'package:oly_mobile/domain/entities.dart';
import 'package:oly_mobile/ui/player/position_saver.dart';
import 'package:oly_mobile/ui/player/subtitle_overlay.dart';
import 'package:oly_mobile/ui/providers.dart';
import 'package:oly_mobile/ui/screens/player_screen.dart';

import '../support/fakes.dart';
import 'widget_support.dart';

const _subs = SubtitleSet(
  en: [Cue(1000, 3000, 'Hello brave world'), Cue(4000, 6000, 'Second line')],
  fa: [Cue(1000, 3000, 'سلام دنیای شجاع'), Cue(4000, 6000, 'خط دوم')],
);

Widget overlay(SubtitleMode mode, int pos, {void Function(WordTap)? onTap}) => Directionality(
      textDirection: TextDirection.ltr,
      child: SizedBox(width: 400, height: 225, child: SubtitleOverlay(subtitles: _subs, prefs: SubtitlePrefs(mode: mode), positionMs: pos, onWordTap: onTap ?? (_) {})),
    );

/// Pumps the overlay and lets the short cue cross-fade finish, so only the current cue is in the tree.
Future<void> pumpOverlay(WidgetTester tester, Widget w) async {
  await tester.pumpWidget(w);
  await tester.pump(const Duration(milliseconds: 200));
}

void main() {
  group('SubtitleOverlay', () {
    testWidgets('dual shows both languages at the current time and follows time', (tester) async {
      await pumpOverlay(tester, overlay(SubtitleMode.dual, 1500));
      expect(find.text('Hello'), findsOneWidget);
      expect(find.text('سلام'), findsOneWidget);
      await pumpOverlay(tester, overlay(SubtitleMode.dual, 3500));
      expect(find.byType(Text), findsNothing, reason: 'gap between cues');
      await pumpOverlay(tester, overlay(SubtitleMode.dual, 4500));
      expect(find.text('Second'), findsOneWidget);
    });

    testWidgets('en only, fa only and off', (tester) async {
      await pumpOverlay(tester, overlay(SubtitleMode.en, 1500));
      expect(find.text('Hello'), findsOneWidget);
      expect(find.text('سلام'), findsNothing);
      await pumpOverlay(tester, overlay(SubtitleMode.fa, 1500));
      expect(find.text('Hello'), findsNothing);
      expect(find.text('سلام'), findsOneWidget);
      await pumpOverlay(tester, overlay(SubtitleMode.off, 1500));
      expect(find.byType(Text), findsNothing);
    });

    testWidgets('Persian lines are right to left', (tester) async {
      await pumpOverlay(tester, overlay(SubtitleMode.fa, 1500));
      final ctx = tester.element(find.text('سلام'));
      expect(Directionality.of(ctx), TextDirection.rtl);
      await pumpOverlay(tester, overlay(SubtitleMode.en, 1500));
      expect(Directionality.of(tester.element(find.text('Hello'))), TextDirection.ltr);
    });

    testWidgets('tapping a word reports it without punctuation, with the other language as translation', (tester) async {
      WordTap? got;
      await pumpOverlay(tester, overlay(SubtitleMode.dual, 1500, onTap: (t) => got = t));
      await tester.tap(find.text('brave'));
      expect(got!.word, 'brave');
      expect(got!.language, 'en');
      expect(got!.counterpart, 'سلام دنیای شجاع');
      await tester.tap(find.text('دنیای'));
      expect(got!.language, 'fa');
      expect(got!.counterpart, 'Hello brave world');
    });

    test('cleanWord strips edge punctuation only', () {
      expect(cleanWord('"world,"'), 'world');
      expect(cleanWord("don't"), "don't");
      expect(cleanWord('...'), '');
    });

    testWidgets('words are labelled buttons for screen readers', (tester) async {
      final handle = tester.ensureSemantics();
      await pumpOverlay(tester, overlay(SubtitleMode.en, 1500));
      expect(tester.getSemantics(find.text('brave')), matchesSemantics(label: 'brave', isButton: true, hasTapAction: true));
      handle.dispose();
    });
  });

  group('PlayerScreen', () {
    FakeHttpClient serve() => FakeHttpClient((r) {
          final p = r.url.path;
          if (p.contains('/tracks/en/')) return FakeResponse(200, body: sampleEnVtt);
          if (p.contains('/tracks/fa/')) return FakeResponse(200, body: sampleFaVtt);
          if (p.endsWith('/sync/pull')) return FakeResponse.json({'changes': [], 'cursor': 0, 'has_more': false, 'full_resync_required': false});
          if (p.endsWith('/sync/push')) return FakeResponse.json({'accepted': [], 'rejected': [], 'cursor': 0});
          return FakeResponse(404);
        });

    VideoSummary video() => VideoSummary(
          ref: 'yt:$ytA',
          youtubeId: ytA,
          title: 'My talk',
          durationS: 600,
          languages: const ['en', 'fa'],
          tracks: const [TrackRef(id: 'main', language: 'en', ytId: ytA, hlc: '1'), TrackRef(id: 'main', language: 'fa', ytId: ytA, hlc: '2')],
        );

    testWidgets('overlay follows the player time; tapping a word pauses and shows the card; closing resumes', (tester) async {
      final player = FakePlayerPort();
      await pumpApp(tester, PlayerScreen(video: video()), http: serve(), player: player);
      await tester.pumpAndSettle();
      player.tick(1500);
      await tester.pump();
      expect(find.text('Hello'), findsOneWidget);
      expect(find.text('سلام'), findsOneWidget);
      await tester.tap(find.text('brave'));
      await tester.pumpAndSettle();
      expect(player.pauses, 1);
      expect(find.text('Word'), findsOneWidget);
      expect(find.text('سلام دنیای شجاع'), findsWidgets);
      await tester.tap(find.byTooltip('Close'));
      await tester.pumpAndSettle();
      expect(player.plays, 1, reason: 'resumes because it was playing');
      expect(find.text('Word'), findsNothing);
      player.tick(4500);
      await tester.pump();
      expect(find.text('Second'), findsOneWidget);
    });

    testWidgets('the mode pill switches what is shown', (tester) async {
      final player = FakePlayerPort();
      await pumpApp(tester, PlayerScreen(video: video()), http: serve(), player: player);
      await tester.pumpAndSettle();
      player.tick(1500);
      await tester.pump();
      await tester.tap(find.widgetWithText(InkWell, 'Persian'));
      await tester.pump(const Duration(milliseconds: 400));
      expect(find.text('Hello'), findsNothing);
      expect(find.text('سلام'), findsOneWidget);
    });

    testWidgets('leaving saves the position locally and pushes it through sync', (tester) async {
      final player = FakePlayerPort();
      final http = serve();
      final store = MemoryLocalStore();
      final container = await pumpApp(tester, PlayerScreen(video: video()), http: http, player: player, store: store);
      await tester.pumpAndSettle();
      player.tick(95000);
      await tester.pump();
      await tester.pumpWidget(const SizedBox()); // screen closed
      await tester.pumpAndSettle();
      final saved = container.read(positionsProvider).value!['yt:$ytA']!;
      expect(saved.positionS, 95);
      expect(player.disposed, isTrue);
      expect(http.to('/sync/push'), isNotEmpty);
    });

    testWidgets('failed subtitles show a retry; community picker offers community tracks', (tester) async {
      final player = FakePlayerPort();
      final http = FakeHttpClient((r) {
        final p = r.url.path;
        if (p.contains('/me/library')) return FakeResponse(500);
        if (p.endsWith('/lookup')) return FakeResponse.json({'matches': [{'video': {'id': 3}}]});
        if (p.endsWith('/videos/3')) return FakeResponse.json({'id': 3, 'tracks': [{'id': 9, 'language': 'en', 'kind': 'subtitle'}]});
        if (p.endsWith('/tracks/9/content')) return FakeResponse(200, body: sampleEnVtt);
        return FakeResponse.json({'changes': [], 'cursor': 0, 'has_more': false, 'full_resync_required': false});
      });
      await pumpApp(tester, PlayerScreen(video: video()), http: http, player: player);
      await tester.pumpAndSettle(const Duration(seconds: 10));
      expect(find.text('Try again'), findsOneWidget);
      await tester.ensureVisible(find.text('Community subtitles')); // the quick actions scroll sideways
      await tester.pump();
      await tester.tap(find.text('Community subtitles'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Use these subtitles'));
      await tester.pumpAndSettle();
      player.tick(1500);
      await tester.pump();
      expect(find.text('Hello'), findsOneWidget);
    });

    testWidgets('a video that cannot be embedded shows a message and an open-on-YouTube action', (tester) async {
      final player = FakePlayerPort();
      await pumpApp(tester, PlayerScreen(video: video()), http: serve(), player: player);
      await tester.pumpAndSettle();
      player.state.value = player.state.value.copyWith(failed: true);
      await tester.pump();
      expect(find.text('This video cannot be played in the app.'), findsOneWidget);
      expect(find.text('Open on YouTube'), findsOneWidget);
    });
  });

  group('PositionSaver', () {
    test('saves at most every interval while playing, flushes on demand and on close', () async {
      final saved = <int>[];
      var syncs = 0;
      final s = PositionSaver(onSave: (p, d) async => saved.add(p), onSync: () async => syncs++, saveEvery: const Duration(milliseconds: 30), syncEvery: const Duration(milliseconds: 60));
      for (var i = 1; i <= 5; i++) {
        s.update(i * 1000, 600000);
        await Future<void>.delayed(const Duration(milliseconds: 20));
      }
      expect(saved.length, lessThan(5), reason: 'throttled, not one write per tick');
      s.update(9000, 600000);
      await s.flush();
      expect(saved.last, 9000);
      s.update(9000, 600000);
      final before = saved.length;
      await s.close();
      expect(saved.length, before, reason: 'unchanged position is not rewritten');
      expect(syncs, greaterThan(0));
      s.update(99000, 600000); // ignored after close
      await Future<void>.delayed(const Duration(milliseconds: 50));
      expect(saved.last, 9000);
    });
  });
}
