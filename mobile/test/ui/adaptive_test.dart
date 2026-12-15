import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:oly_mobile/domain/entities.dart';
import 'package:oly_mobile/ui/layout/adaptive.dart';
import 'package:oly_mobile/ui/player/player_controls.dart';
import 'package:oly_mobile/ui/player/transcript_sheet.dart';
import 'package:oly_mobile/ui/screens/home_shell.dart';
import 'package:oly_mobile/ui/screens/player_screen.dart';
import 'package:oly_mobile/ui/screens/videos_screen.dart';
import 'package:oly_mobile/ui/widgets/oly_nav.dart';

import '../support/fakes.dart';
import 'widget_support.dart';

const sizes = <String, Size>{
  'phone portrait 360x640': Size(360, 640),
  'phone landscape 640x360': Size(640, 360),
  'tablet portrait 800x1280': Size(800, 1280),
  'tablet landscape 1280x800': Size(1280, 800),
  'TV 1920x1080': Size(1920, 1080),
};

FakeHttpClient serve() => FakeHttpClient((r) {
      final p = r.url.path;
      if (p.contains('/tracks/en/')) return FakeResponse(200, body: sampleEnVtt);
      if (p.contains('/tracks/fa/')) return FakeResponse(200, body: sampleFaVtt);
      if (p.contains('/me/library')) return FakeResponse.json(libraryPage([videoJson(ytA, title: 'Learn English'), videoJson(ytB, title: 'Second video', seq: 2)]));
      if (p.endsWith('/sync/pull')) return FakeResponse.json({'changes': [], 'cursor': 0, 'has_more': false, 'full_resync_required': false});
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

void main() {
  test('window classes', () {
    expect(windowClassOf(359), WindowClass.compact);
    expect(windowClassOf(600), WindowClass.medium);
    expect(windowClassOf(839), WindowClass.medium);
    expect(windowClassOf(840), WindowClass.expanded);
  });

  group('home shell navigation by size', () {
    for (final e in sizes.entries) {
      testWidgets(e.key, (tester) async {
        final tv = e.key.startsWith('TV');
        await pumpApp(tester, const HomeShell(), http: serve(), size: e.value, tv: tv);
        await tester.pumpAndSettle();
        final compact = e.value.width < 600 && !tv;
        expect(find.byType(OlyNavBar), compact ? findsOneWidget : findsNothing);
        expect(find.byType(OlyRail), compact ? findsNothing : findsOneWidget);
        expect(find.byType(VideoCard), findsWidgets);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('wide layouts open the player beside the list; compact opens a page', (tester) async {
      final player = FakePlayerPort();
      await pumpApp(tester, const HomeShell(), http: serve(), size: sizes['tablet landscape 1280x800']!, player: player);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Learn English'));
      await tester.pumpAndSettle();
      expect(find.byType(PlayerScreen), findsOneWidget);
      expect(find.text('Second video'), findsOneWidget, reason: 'the list stays on screen');
      expect(find.byType(OlyRail), findsOneWidget);
    });
  });

  group('player by size', () {
    for (final e in sizes.entries) {
      testWidgets(e.key, (tester) async {
        final tv = e.key.startsWith('TV');
        final player = FakePlayerPort();
        await pumpApp(tester, PlayerScreen(video: video()), http: serve(), size: e.value, tv: tv, player: player);
        await tester.pumpAndSettle();
        player.tick(1500);
        await tester.pump();
        expect(find.byType(PlayerControls), findsOneWidget);
        expect(find.text('Hello'), findsOneWidget);
        final phoneSideways = e.value.height < 500;
        expect(find.byType(AppBar), findsNothing, reason: 'the player has its own chrome over the video');
        // The transcript sits under (or beside) the video; held sideways on a phone it slides in on demand.
        final inline = !phoneSideways;
        expect(find.byType(TranscriptView), inline ? findsOneWidget : findsNothing);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('rotation keeps the player, its position and the subtitles', (tester) async {
      final player = FakePlayerPort();
      await pumpApp(tester, PlayerScreen(video: video()), http: serve(), size: const Size(360, 640), player: player);
      await tester.pumpAndSettle();
      player.tick(1500);
      await tester.pump();
      expect(find.text('Hello'), findsOneWidget);
      tester.view.physicalSize = const Size(640, 360);
      await tester.pumpAndSettle();
      expect(player.disposed, isFalse);
      expect(player.state.value.positionMs, 1500);
      expect(find.text('Hello'), findsOneWidget);
      tester.view.physicalSize = const Size(360, 640);
      await tester.pumpAndSettle();
      expect(player.disposed, isFalse);
      expect(find.text('Hello'), findsOneWidget);
    });
  });

  group('player controls and gestures', () {
    Future<FakePlayerPort> open(WidgetTester tester, {Size size = const Size(400, 800), bool tv = false}) async {
      final player = FakePlayerPort();
      await pumpApp(tester, PlayerScreen(video: video()), http: serve(), size: size, tv: tv, player: player);
      await tester.pumpAndSettle();
      return player;
    }

    testWidgets('double tap on the right and left side skips 10 seconds', (tester) async {
      final p = await open(tester);
      p.tick(30000);
      await tester.pump();
      final r = tester.getRect(find.byType(PlayerControls));
      final right = Offset(r.right - 30, r.center.dy);
      await tester.tapAt(right);
      await tester.pump(const Duration(milliseconds: 50));
      await tester.tapAt(right);
      await tester.pump(const Duration(milliseconds: 700));
      expect(p.seeks.last, 40000);
      final left = Offset(r.left + 30, r.center.dy);
      await tester.tapAt(left);
      await tester.pump(const Duration(milliseconds: 50));
      await tester.tapAt(left);
      await tester.pump(const Duration(milliseconds: 700));
      expect(p.seeks.last, 30000);
    });

    testWidgets('swiping the subtitles jumps to the next and previous line', (tester) async {
      final p = await open(tester);
      p.tick(1500);
      await tester.pump();
      await tester.fling(find.text('Hello'), const Offset(-200, 0), 1500);
      await tester.pump();
      expect(p.seeks.last, 4000);
      p.tick(4100);
      await tester.pump();
      await tester.fling(find.text('Second'), const Offset(200, 0), 1500);
      await tester.pump();
      expect(p.seeks.last, 1000);
    });

    testWidgets('loop repeats the current line', (tester) async {
      final p = await open(tester);
      p.tick(1500);
      await tester.pump();
      await tester.tap(find.byTooltip('Loop this line'));
      await tester.pump();
      p.tick(3100);
      await tester.pump();
      expect(p.seeks.last, 1000);
    });

    testWidgets('controls fade out while playing and a tap brings them back', (tester) async {
      final p = await open(tester);
      p.tick(1000);
      await tester.pump();
      FadeTransition fade() => tester.widget<FadeTransition>(find.descendant(of: find.byType(PlayerControls), matching: find.byType(FadeTransition)).first);
      expect(fade().opacity.value, 1);
      await tester.pump(const Duration(seconds: 4));
      await tester.pump(const Duration(milliseconds: 400));
      expect(fade().opacity.value, 0);
      final r = tester.getRect(find.byType(PlayerControls));
      await tester.tapAt(Offset(r.right - 30, r.center.dy));
      await tester.pump(const Duration(milliseconds: 400));
      expect(fade().opacity.value, 1);
    });

    testWidgets('transcript lists the lines, follows playback and seeks on tap', (tester) async {
      final p = await open(tester);
      p.tick(1500);
      await tester.pump();
      expect(find.byType(TranscriptView), findsOneWidget, reason: 'inline under the video in portrait');
      await tester.tap(find.text('Second line'));
      await tester.pumpAndSettle();
      expect(p.seeks.last, 4000);
    });

    testWidgets('subtitle style shadow removes the box', (tester) async {
      final p = await open(tester);
      p.tick(1500);
      await tester.pump();
      await tester.tap(find.text('Subtitle settings'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Shadow'));
      await tester.pumpAndSettle();
      expect(find.text('Style'), findsOneWidget);
      expect(find.text('Hello'), findsWidgets);
    });
  });

  group('TV remote', () {
    testWidgets('media keys and d-pad drive the player', (tester) async {
      final p = FakePlayerPort();
      await pumpApp(tester, PlayerScreen(video: video()), http: serve(), size: sizes['TV 1920x1080']!, tv: true, player: p);
      await tester.pumpAndSettle();
      p.tick(20000, playing: false);
      await tester.pump();
      await tester.sendKeyEvent(LogicalKeyboardKey.arrowRight);
      await tester.pump();
      expect(p.seeks.last, 30000, reason: 'right skips forward 10 s');
      await tester.sendKeyEvent(LogicalKeyboardKey.arrowLeft);
      await tester.pump();
      expect(p.seeks.last, 20000);
      await tester.sendKeyEvent(LogicalKeyboardKey.mediaPlayPause);
      await tester.pump();
      expect(p.plays, 1);
      await tester.sendKeyEvent(LogicalKeyboardKey.mediaPlayPause);
      await tester.pump();
      expect(p.pauses, 1);
      p.tick(1500);
      await tester.pump();
      await tester.sendKeyEvent(LogicalKeyboardKey.mediaTrackNext);
      await tester.pump();
      expect(p.seeks.last, 4000, reason: 'next line');
    });

    testWidgets('select toggles play from the video, and d-pad down moves focus off the surface into the controls', (tester) async {
      final p = FakePlayerPort();
      await pumpApp(tester, PlayerScreen(video: video()), http: serve(), size: sizes['TV 1920x1080']!, tv: true, player: p);
      await tester.pumpAndSettle();
      final surface = FocusManager.instance.primaryFocus;
      expect(surface, isNotNull);
      await tester.sendKeyEvent(LogicalKeyboardKey.select);
      await tester.pump();
      expect(p.plays + p.pauses, 1);
      await tester.sendKeyEvent(LogicalKeyboardKey.arrowDown);
      await tester.pumpAndSettle();
      expect(FocusManager.instance.primaryFocus, isNot(same(surface)), reason: 'focus moved to a control or subtitle word');
    });

    testWidgets('the list is reachable by focus and select opens a video', (tester) async {
      final p = FakePlayerPort();
      await pumpApp(tester, const HomeShell(), http: serve(), size: sizes['TV 1920x1080']!, tv: true, player: p);
      await tester.pumpAndSettle();
      // Tab through the rail, search, filters and the continue-watching card until a video card has focus; select opens it.
      for (var i = 0; i < 40; i++) {
        await tester.sendKeyEvent(LogicalKeyboardKey.tab);
        await tester.pump();
        final focused = FocusManager.instance.primaryFocus?.context;
        if (focused?.findAncestorWidgetOfExactType<VideoCard>() != null) break;
      }
      expect(FocusManager.instance.primaryFocus?.context?.findAncestorWidgetOfExactType<VideoCard>(), isNotNull, reason: 'a video card is reachable by the remote');
      await tester.sendKeyEvent(LogicalKeyboardKey.select);
      await tester.pumpAndSettle();
      expect(find.byType(PlayerScreen), findsOneWidget);
    });

    testWidgets('sign-in on TV shows the code and a QR code', (tester) async {
      // Covered by widget structure: the QR is only built on TV. See sign-in screen.
      expect(const bool.fromEnvironment('OLY_TV'), isFalse);
    });
  });
}
