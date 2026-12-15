import 'dart:io';

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path_provider/path_provider.dart';

import 'core/storage/local_store.dart';
import 'demo/demo_hub.dart';
import 'demo/demo_social.dart';
import 'ui/app.dart';
import 'ui/layout/adaptive.dart';
import 'ui/providers.dart';
import 'ui/social_providers.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final support = await getApplicationSupportDirectory();
  final tv = await detectTv();
  final store = FileLocalStore(Directory('${support.path}${Platform.pathSeparator}cache'));
  runApp(ProviderScope(
    // Failed loads are reported to the user with a retry button; no hidden automatic retry storms on top of the
    // HTTP client's own bounded retry.
    retry: (_, _) => null,
    overrides: [
      localStoreProvider.overrideWithValue(store),
      isTvProvider.overrideWithValue(tv),
      // Demo builds only (compile-time flag): canned Hub answers and a signed-in token, see demo/demo_hub.dart.
      if (demoMode) ...[httpClientProvider.overrideWithValue(DemoHubClient()), tokenStoreProvider.overrideWithValue(DemoTokenStore()), communityRepositoryProvider.overrideWithValue(DemoCommunityRepository()), learnRepositoryProvider.overrideWithValue(DemoLearnRepository()), meaningSourceProvider.overrideWithValue(const DemoMeaningSource())],
    ],
    child: const OlyApp(),
  ));
}
