import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:http/http.dart' as http;
import 'package:url_launcher/url_launcher.dart';

import '../core/config.dart';
import '../core/net/api_client.dart';
import '../core/net/cancel_token.dart';
import '../core/storage/local_store.dart';
import '../core/storage/token_store.dart';
import '../data/auth_repository.dart';
import '../data/hub_api.dart';
import '../data/meaning_source.dart';
import '../data/position_sync.dart';
import '../data/prefs_repository.dart';
import '../data/subtitles_repository.dart';
import '../data/videos_repository.dart';
import '../domain/entities.dart';
import '../domain/position_book.dart';
import 'auth_controller.dart';
import 'player/player_port.dart';
import 'player/youtube_player_port.dart';

// ---- infrastructure (overridden in tests) ----

/// Must be overridden at startup with the real store (file-backed) or an in-memory one in tests.
final localStoreProvider = Provider<LocalStore>((ref) => throw UnimplementedError('localStoreProvider must be overridden'));

final tokenStoreProvider = Provider<TokenStore>((ref) => SecureTokenStore());

final httpClientProvider = Provider<http.Client>((ref) {
  final client = http.Client(); // TLS: system trust store
  ref.onDispose(client.close);
  return client;
});

final apiClientProvider = Provider<ApiClient>((ref) {
  final tokens = ref.watch(tokenStoreProvider);
  return ApiClient(
    client: ref.watch(httpClientProvider),
    bases: AppConfig.bases,
    readToken: tokens.readToken,
    // Read lazily: the auth controller itself depends on this client.
    onUnauthorized: () => ref.read(authControllerProvider.notifier).onUnauthorized(),
  );
});

final hubApiProvider = Provider<HubApi>((ref) => HubApi(ref.watch(apiClientProvider)));

/// Opens a URL in the system browser (Custom Tabs on Android). Replaceable in tests.
typedef UrlOpener = Future<bool> Function(Uri uri);

final urlOpenerProvider = Provider<UrlOpener>((ref) => (uri) async {
      if (await launchUrl(uri, mode: LaunchMode.inAppBrowserView)) return true;
      return launchUrl(uri, mode: LaunchMode.externalApplication);
    });

final playerPortFactoryProvider = Provider<PlayerPortFactory>((ref) => YoutubePlayerPort.create);

// ---- repositories ----

final authRepositoryProvider = Provider<AuthRepository>((ref) => AuthRepository(ref.watch(hubApiProvider), ref.watch(tokenStoreProvider), ref.watch(localStoreProvider)));

final videosRepositoryProvider = Provider<VideosRepository>((ref) => VideosRepository(ref.watch(hubApiProvider), ref.watch(localStoreProvider)));

final subtitlesRepositoryProvider = Provider<SubtitlesRepository>((ref) => SubtitlesRepository(ref.watch(hubApiProvider), ref.watch(localStoreProvider)));

final prefsRepositoryProvider = Provider<PrefsRepository>((ref) => PrefsRepository(ref.watch(localStoreProvider)));

final positionSyncProvider = Provider<PositionSync>((ref) {
  final sync = PositionSync(api: ref.watch(hubApiProvider), store: ref.watch(localStoreProvider), deviceId: ref.watch(authRepositoryProvider).deviceId);
  ref.onDispose(sync.dispose);
  return sync;
});

// ---- device preferences ----

class LocaleController extends AsyncNotifier<String> {
  @override
  Future<String> build() => ref.read(prefsRepositoryProvider).loadLocale();

  Future<void> set(String code) async {
    state = AsyncData(code);
    await ref.read(prefsRepositoryProvider).saveLocale(code);
  }
}

final localeProvider = AsyncNotifierProvider<LocaleController, String>(LocaleController.new);

class ThemeModeController extends AsyncNotifier<String> {
  @override
  Future<String> build() => ref.read(prefsRepositoryProvider).loadTheme();

  Future<void> set(String mode) async {
    state = AsyncData(mode);
    await ref.read(prefsRepositoryProvider).saveTheme(mode);
  }
}

final themeModeProvider = AsyncNotifierProvider<ThemeModeController, String>(ThemeModeController.new);

/// Whether the first-run introduction was shown (once per device, kept after sign-out).
class IntroSeenController extends AsyncNotifier<bool> {
  @override
  Future<bool> build() => ref.read(prefsRepositoryProvider).loadIntroSeen();

  Future<void> markSeen() async {
    state = const AsyncData(true);
    await ref.read(prefsRepositoryProvider).saveIntroSeen();
  }
}

final introSeenProvider = AsyncNotifierProvider<IntroSeenController, bool>(IntroSeenController.new);

class SubtitlePrefsController extends AsyncNotifier<SubtitlePrefs> {
  @override
  Future<SubtitlePrefs> build() => ref.read(prefsRepositoryProvider).loadSubtitles();

  Future<void> change(SubtitlePrefs Function(SubtitlePrefs) edit) async {
    final next = edit(state.value ?? const SubtitlePrefs());
    state = AsyncData(next);
    await ref.read(prefsRepositoryProvider).saveSubtitles(next);
  }
}

final subtitlePrefsProvider = AsyncNotifierProvider<SubtitlePrefsController, SubtitlePrefs>(SubtitlePrefsController.new);

// ---- positions ----

/// Local positions merged with what the Hub sync delivers. Local saves never wait for the network.
class PositionsController extends AsyncNotifier<Map<String, PositionRecord>> {
  StreamSubscription<Map<String, PositionRecord>>? _sub;

  @override
  Future<Map<String, PositionRecord>> build() async {
    final sync = ref.watch(positionSyncProvider);
    await sync.load();
    _sub = sync.changes.listen((m) => state = AsyncData(m));
    ref.onDispose(() => _sub?.cancel());
    return sync.positions;
  }

  Future<void> save({required String videoRef, required double positionS, required bool watched, double? durationS}) async {
    final sync = ref.read(positionSyncProvider);
    await sync.save(videoRef: videoRef, positionS: positionS, watched: watched, durationS: durationS);
    if (ref.mounted) state = AsyncData(sync.positions);
  }

  /// Best-effort background sync; a failure is not user-visible (the next one retries).
  Future<void> syncNow() async {
    try {
      await ref.read(positionSyncProvider).sync();
      if (ref.mounted) state = AsyncData(ref.read(positionSyncProvider).positions);
    } on Object {
      // Offline or rate limited: dirty records stay queued.
    }
  }
}

final positionsProvider = AsyncNotifierProvider<PositionsController, Map<String, PositionRecord>>(PositionsController.new);

// ---- my videos ----

class VideoListController extends AsyncNotifier<VideoList> {
  int _generation = 0;
  CancelToken? _cancel;

  @override
  Future<VideoList> build() {
    ref.onDispose(() => _cancel?.cancel());
    return _load();
  }

  Future<VideoList> _load() async {
    _cancel?.cancel();
    final cancel = _cancel = CancelToken();
    final list = await ref.read(videosRepositoryProvider).load(cancel: cancel);
    unawaited(ref.read(positionsProvider.notifier).syncNow());
    return list;
  }

  /// Pull to refresh. Keeps the current list visible; a slower, older answer never overwrites a newer one.
  Future<void> refresh() async {
    final mine = ++_generation;
    try {
      final list = await _load();
      if (ref.mounted && mine == _generation) state = AsyncData(list);
    } on Object catch (e, st) {
      if (!ref.mounted || mine != _generation) return;
      // Keep showing the old list when one exists; the error surfaces only when there is nothing to show.
      if (state.value == null) state = AsyncError(e, st);
    }
  }
}

final videoListProvider = AsyncNotifierProvider<VideoListController, VideoList>(VideoListController.new);

/// The list with local positions applied (the book is a superset of what the server list carries).
final myVideosProvider = Provider<AsyncValue<VideoList>>((ref) {
  final list = ref.watch(videoListProvider);
  final positions = ref.watch(positionsProvider).value ?? const {};
  return list.whenData((l) => VideoList(
        [
          for (final v in l.videos)
            if (positions[v.ref] case final p?) v.withPosition(p.positionS, p.watched) else v,
        ],
        fromCache: l.fromCache,
        fetchedAt: l.fetchedAt,
      ));
});

// ---- subtitles of one video ----

class SubtitlesRequest {
  const SubtitlesRequest(this.video);

  final VideoSummary video;

  @override
  bool operator ==(Object other) => other is SubtitlesRequest && other.video.ref == video.ref;

  @override
  int get hashCode => video.ref.hashCode;
}

class SubtitlesController extends AsyncNotifier<SubtitleSet> {
  SubtitlesController(this.request);

  final SubtitlesRequest request;
  int _generation = 0;
  CancelToken? _cancel;

  @override
  Future<SubtitleSet> build() {
    ref.onDispose(() => _cancel?.cancel());
    return _load(request.video.tracks);
  }

  Future<SubtitleSet> _load(List<TrackRef> tracks) {
    _cancel?.cancel();
    final cancel = _cancel = CancelToken();
    return ref.read(subtitlesRepositoryProvider).load(tracks, cancel: cancel);
  }

  /// Switches to a set of tracks (own or community). Only the latest switch may set the state.
  Future<void> use(List<TrackRef> tracks) async {
    final mine = ++_generation;
    state = const AsyncLoading<SubtitleSet>(); // keeps the previous value while loading
    final next = await AsyncValue.guard(() => _load(tracks));
    if (ref.mounted && mine == _generation) state = next;
  }

  Future<void> reload() => use(request.video.tracks);
}

final subtitlesProvider = AsyncNotifierProvider.autoDispose.family<SubtitlesController, SubtitleSet, SubtitlesRequest>(SubtitlesController.new);

/// Community subtitle tracks for a YouTube video (empty when the Hub has none).
final communityTracksProvider = FutureProvider.autoDispose.family<List<TrackRef>, String>((ref, youtubeId) {
  final cancel = CancelToken();
  ref.onDispose(cancel.cancel);
  return ref.watch(subtitlesRepositoryProvider).communityTracks(youtubeId, cancel: cancel);
});

// ---- word meanings ----

final meaningSourceProvider = Provider<MeaningSource>((ref) => const NoMeaningSource());

/// Meaning of one tapped word; key is (word, language). Not kept once the card closes.
final wordMeaningProvider = FutureProvider.autoDispose.family<WordMeaning?, (String, String)>((ref, key) => ref.watch(meaningSourceProvider).lookup(key.$1, key.$2));
