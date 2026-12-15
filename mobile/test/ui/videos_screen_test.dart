import 'package:flutter/gestures.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:oly_mobile/core/storage/local_store.dart';
import 'package:oly_mobile/ui/providers.dart';
import 'package:oly_mobile/ui/screens/videos_screen.dart';

import '../support/fakes.dart';
import 'widget_support.dart';

void main() {
  testWidgets('shows videos with title, duration and progress', (tester) async {
    final http = FakeHttpClient((r) => r.url.path.contains('/me/library')
        ? FakeResponse.json(libraryPage([videoJson(ytA, title: 'Learn English', duration: 3900, position: 1950)]))
        : FakeResponse.json({'changes': [], 'cursor': 0, 'has_more': false, 'full_resync_required': false}));
    await pumpApp(tester, const VideosScreen(), http: http);
    await tester.pumpAndSettle();
    // A video in progress is both the continue-watching hero and a row of the list.
    expect(find.text('Learn English'), findsNWidgets(2));
    expect(find.text('Continue watching'), findsOneWidget);
    expect(find.textContaining('1h 5m'), findsWidgets);
    expect(find.textContaining('50% watched'), findsWidgets);
    expect(find.text('EN · FA'), findsOneWidget, reason: 'languages are one tidy badge group');
  });

  testWidgets('empty state explains how videos get here', (tester) async {
    final http = FakeHttpClient((r) => FakeResponse.json(libraryPage([], cursor: 0)));
    await pumpApp(tester, const VideosScreen(), http: http);
    await tester.pumpAndSettle();
    expect(find.text('No videos yet'), findsOneWidget);
  });

  testWidgets('offline with a saved list shows the banner and the saved videos', (tester) async {
    final store = MemoryLocalStore();
    var online = true;
    final http = FakeHttpClient((r) => online ? FakeResponse.json(libraryPage([videoJson(ytA, title: 'Saved one')])) : throw Exception('offline'));
    final container = await pumpApp(tester, const VideosScreen(), http: http, store: store);
    await tester.pumpAndSettle();
    expect(find.text('Saved one'), findsOneWidget);
    online = false;
    await container.read(videoListProvider.notifier).refresh();
    await tester.pumpAndSettle();
    expect(find.textContaining('offline'), findsOneWidget);
    expect(find.text('Saved one'), findsOneWidget);
  });

  testWidgets('offline with nothing saved shows an explanation and a retry that recovers', (tester) async {
    var online = false;
    final http = FakeHttpClient((r) => online ? FakeResponse.json(libraryPage([videoJson(ytA, title: 'Back online')])) : throw Exception('offline'));
    await pumpApp(tester, const VideosScreen(), http: http);
    await tester.pumpAndSettle(const Duration(seconds: 10));
    expect(find.textContaining('nothing is saved'), findsOneWidget);
    online = true;
    await tester.tap(find.text('Try again'));
    await tester.pumpAndSettle();
    expect(find.text('Back online'), findsOneWidget);
  });

  testWidgets('a server error shows the error state', (tester) async {
    final http = FakeHttpClient((r) => FakeResponse(500));
    await pumpApp(tester, const VideosScreen(), http: http);
    await tester.pumpAndSettle();
    expect(find.text('Something went wrong'), findsOneWidget);
  });

  testWidgets('pull to refresh reloads the list', (tester) async {
    var title = 'First';
    var cursor = 0;
    final http = FakeHttpClient((r) => FakeResponse.json(libraryPage([videoJson(ytA, title: title)], cursor: ++cursor)));
    await pumpApp(tester, const VideosScreen(), http: http);
    await tester.pumpAndSettle();
    title = 'Second';
    await tester.fling(find.byType(Scrollable).first, const Offset(0, 400), 1000, warnIfMissed: false, deviceKind: PointerDeviceKind.touch);
    await tester.pumpAndSettle();
    expect(find.text('Second'), findsOneWidget);
  });
}
