import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:oly_mobile/core/storage/local_store.dart';
import 'package:oly_mobile/core/storage/token_store.dart';
import 'package:oly_mobile/data/auth_repository.dart';
import 'package:oly_mobile/ui/auth_controller.dart';
import 'package:oly_mobile/ui/providers.dart';

import '../support/fakes.dart';

Map<String, Object?> codeJson() => {'device_code': 'd' * 48, 'user_code': 'BCDF-2345', 'expires_in': 900, 'interval': 5, 'verification_uri': 'https://pisheyar.com/device'};

class Harness {
  Harness(this.http, {String? token}) {
    tokens.token = token;
    container = ProviderContainer(overrides: [
      localStoreProvider.overrideWithValue(store),
      tokenStoreProvider.overrideWithValue(tokens),
      httpClientProvider.overrideWithValue(http),
      urlOpenerProvider.overrideWithValue((u) async {
        opened.add(u);
        return true;
      }),
      authRepositoryProvider.overrideWith((ref) => AuthRepository(ref.watch(hubApiProvider), tokens, store, sleep: (_) => Future<void>.delayed(Duration.zero))),
    ]);
  }

  final FakeHttpClient http;
  final MemoryTokenStore tokens = MemoryTokenStore();
  final MemoryLocalStore store = MemoryLocalStore();
  final List<Uri> opened = [];
  late final ProviderContainer container;

  AuthState get state => container.read(authControllerProvider);
  AuthController get ctl => container.read(authControllerProvider.notifier);

  Future<void> settle() async {
    for (var i = 0; i < 20; i++) {
      await Future<void>.delayed(Duration.zero);
    }
  }
}

void main() {
  test('no token: restores to signed out', () async {
    final h = Harness(FakeHttpClient((r) => FakeResponse(500)));
    h.container.listen(authControllerProvider, (_, _) {});
    await h.settle();
    expect(h.state.phase, AuthPhase.signedOut);
  });

  test('a stored token shows the app at once and loads the user', () async {
    final h = Harness(FakeHttpClient((r) => FakeResponse.json({'id': 1, 'name': 'Sajjad', 'email': 'a@b.c', 'role': 'user', 'reputation': 0})), token: 'tok');
    h.container.listen(authControllerProvider, (_, _) {});
    await h.settle();
    expect(h.state.phase, AuthPhase.signedIn);
    expect(h.state.user?.name, 'Sajjad');
  });

  test('offline restore keeps the user signed in', () async {
    final h = Harness(FakeHttpClient((r) => throw Exception('offline')), token: 'tok');
    h.container.listen(authControllerProvider, (_, _) {});
    await h.settle();
    expect(h.state.phase, AuthPhase.signedIn);
  });

  test('device flow: code, browser opened with the code, pending then approved stores the token', () async {
    var polls = 0;
    final http = FakeHttpClient((r) {
      if (r.url.path.endsWith('/device/code')) return FakeResponse.json(codeJson(), status: 201);
      if (r.url.path.endsWith('/device/token')) return ++polls < 3 ? FakeResponse.json({'error': 'authorization_pending'}, status: 202) : FakeResponse.json({'access_token': 'secret-token', 'token_type': 'Bearer', 'device_id': 4});
      return FakeResponse.json({'id': 1, 'name': 'Sajjad', 'email': 'e', 'role': 'user', 'reputation': 0});
    });
    final h = Harness(http);
    h.container.listen(authControllerProvider, (_, _) {});
    await h.settle();
    final f = h.ctl.startSignIn();
    await f;
    expect(h.state.isSignedIn, isTrue);
    expect(h.tokens.token, 'secret-token');
    expect(h.opened.single.toString(), 'https://pisheyar.com/device?code=BCDF-2345');
    expect(polls, 3);
    expect(http.to('device/code').single.headers.containsKey('Authorization'), isFalse);
  });

  test('a denied request returns to sign-in with a notice, and a second tap while waiting is ignored', () async {
    final http = FakeHttpClient((r) {
      if (r.url.path.endsWith('/device/code')) return FakeResponse.json(codeJson(), status: 201);
      return FakeResponse.json({'error': 'access_denied', 'title': 'Access denied'}, status: 400);
    });
    final h = Harness(http);
    h.container.listen(authControllerProvider, (_, _) {});
    await h.settle();
    await Future.wait([h.ctl.startSignIn(), h.ctl.startSignIn()]);
    expect(h.state.phase, AuthPhase.signedOut);
    expect(h.state.notice, AuthNotice.denied);
    expect(http.to('device/code').length, 1);
    expect(h.tokens.token, isNull);
  });

  test('an untrusted verification host is refused', () async {
    final http = FakeHttpClient((r) => FakeResponse.json({...codeJson(), 'verification_uri': 'https://evil.example/device'}, status: 201));
    final h = Harness(http);
    h.container.listen(authControllerProvider, (_, _) {});
    await h.settle();
    await h.ctl.startSignIn();
    expect(h.state.notice, AuthNotice.failed);
    expect(h.opened, isEmpty);
  });

  test('a 401 from any call signs out, clears the token and per-account cache', () async {
    final http = FakeHttpClient((r) => FakeResponse.json({'id': 1, 'name': 'S', 'email': 'e', 'role': 'user', 'reputation': 0}));
    final h = Harness(http, token: 'tok');
    h.container.listen(authControllerProvider, (_, _) {});
    await h.settle();
    h.store.data['acct:videos:v1'] = 'cached';
    h.store.data['prefs:locale'] = 'en';
    http.handler = (r) => FakeResponse(401);
    await expectLater(h.container.read(hubApiProvider).me(), throwsA(anything));
    await h.settle();
    expect(h.state.phase, AuthPhase.signedOut);
    expect(h.state.notice, AuthNotice.sessionExpired);
    expect(h.tokens.token, isNull);
    expect(h.store.data.containsKey('acct:videos:v1'), isFalse);
    expect(h.store.data['prefs:locale'], 'en', reason: 'device preferences survive');
  });

  test('sign out revokes remotely but still signs out locally when offline', () async {
    final http = FakeHttpClient((r) => FakeResponse.json({'id': 1, 'name': 'S', 'email': 'e', 'role': 'user', 'reputation': 0}));
    final h = Harness(http, token: 'tok');
    h.container.listen(authControllerProvider, (_, _) {});
    await h.settle();
    http.handler = (r) => throw Exception('offline');
    await h.ctl.signOut();
    expect(h.state.phase, AuthPhase.signedOut);
    expect(h.tokens.token, isNull);
  });

  test('cancelling the sign-in stops polling', () async {
    final http = FakeHttpClient((r) {
      if (r.url.path.endsWith('/device/code')) return FakeResponse.json(codeJson(), status: 201);
      return FakeResponse.json({'error': 'authorization_pending'}, status: 202);
    });
    final h = Harness(http);
    h.container.listen(authControllerProvider, (_, _) {});
    await h.settle();
    final f = h.ctl.startSignIn();
    await Future<void>.delayed(const Duration(milliseconds: 5));
    h.ctl.cancelSignIn();
    await f;
    expect(h.state.phase, AuthPhase.signedOut);
    expect(h.state.notice, AuthNotice.none);
  });
}
