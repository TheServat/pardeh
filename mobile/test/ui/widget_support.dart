import 'package:flutter_localizations/flutter_localizations.dart' show GlobalWidgetsLocalizations;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:oly_mobile/core/net/api_client.dart';
import 'package:oly_mobile/core/storage/local_store.dart';
import 'package:oly_mobile/core/storage/token_store.dart';
import 'package:oly_mobile/ui/auth_controller.dart';
import 'package:oly_mobile/ui/l10n/app_localizations.dart';
import 'package:oly_mobile/ui/layout/adaptive.dart';
import 'package:oly_mobile/ui/providers.dart';
import 'package:oly_mobile/ui/theme/app_theme.dart';

import '../support/fakes.dart';

/// Wraps [home] with the app's theme, localization and a provider scope backed by in-memory fakes.
Future<ProviderContainer> pumpApp(
  WidgetTester tester,
  Widget home, {
  required FakeHttpClient http,
  MemoryLocalStore? store,
  FakePlayerPort? player,
  Locale locale = const Locale('en'),
  Size size = const Size(400, 800),
  bool tv = false,
  bool reducedMotion = true,
}) async {
  // Logical viewport (default a 400x800 phone) so lazily built lists show their content.
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final tokens = MemoryTokenStore()..token = 'tok';
  final container = ProviderContainer(
    retry: (_, _) => null,
    overrides: [
      localStoreProvider.overrideWithValue(store ?? MemoryLocalStore()),
      isTvProvider.overrideWithValue(tv),
      tokenStoreProvider.overrideWithValue(tokens),
      httpClientProvider.overrideWithValue(http),
      // Same client as production but with instant backoff, so retries do not wait on the fake clock.
      apiClientProvider.overrideWith((ref) => ApiClient(
            client: http,
            bases: [Uri.parse('https://a.test')],
            readToken: tokens.readToken,
            onUnauthorized: () => ref.read(authControllerProvider.notifier).onUnauthorized(),
            sleep: (_) async {},
          )),
      if (player != null) playerPortFactoryProvider.overrideWithValue((id, start) => player),
    ],
  );
  addTearDown(container.dispose);
  await tester.pumpWidget(UncontrolledProviderScope(
    container: container,
    child: MaterialApp(
      theme: buildTheme(Brightness.light),
      locale: locale,
      supportedLocales: L10n.supportedLocales,
      localizationsDelegates: const [L10n.delegate, GlobalWidgetsLocalizations.delegate],
      // Reduced motion keeps the endless background animation from blocking pumpAndSettle.
      builder: (context, child) => MediaQuery(data: MediaQuery.of(context).copyWith(disableAnimations: reducedMotion), child: TvScope(enabled: tv, child: child!)),
      home: home,
    ),
  ));
  return container;
}
