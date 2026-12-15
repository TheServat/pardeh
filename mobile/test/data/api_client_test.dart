import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:oly_mobile/core/config.dart';
import 'package:oly_mobile/core/net/api_exception.dart';
import 'package:oly_mobile/core/net/cancel_token.dart';

import '../support/fakes.dart';

void main() {
  final a = Uri.parse('https://a.test');
  final b = Uri.parse('https://b.test');

  test('adds the bearer token, the api prefix and sends GET', () async {
    final http = FakeHttpClient((r) => FakeResponse.json({'ok': true}));
    final res = await buildClient(http).getJson('/me');
    expect(res['ok'], true);
    expect(http.requests.single.url.toString(), 'https://a.test/api/v1/me');
    expect(http.requests.single.headers['Authorization'], 'Bearer tok');
  });

  test('retries 503 with backoff then succeeds, but not a 500', () async {
    var n = 0;
    final http = FakeHttpClient((r) => ++n < 3 ? FakeResponse(503) : FakeResponse.json({'ok': 1}));
    expect((await buildClient(http).getJson('/x'))['ok'], 1);
    expect(n, 3);
    final http500 = FakeHttpClient((r) => FakeResponse(500));
    await expectLater(buildClient(http500).getJson('/x'), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server)));
    expect(http500.requests.length, 1);
  });

  test('gives up after the bounded number of attempts', () async {
    final http = FakeHttpClient((r) => FakeResponse(503));
    await expectLater(buildClient(http).getJson('/x'), throwsA(isA<ApiException>()));
    expect(http.requests.length, 3);
  });

  test('fails over to the next server when the first is unreachable and remembers the good one', () async {
    final http = FakeHttpClient((r) => r.url.host == 'a.test' ? throw Exception('blocked') : FakeResponse.json({'from': 'b'}));
    final c = buildClient(http, bases: [a, b]);
    expect((await c.getJson('/x'))['from'], 'b');
    expect(http.requests.map((r) => r.url.host), ['a.test', 'b.test']);
    http.requests.clear();
    await c.getJson('/x');
    expect(http.requests.map((r) => r.url.host), ['b.test'], reason: 'sticky preference');
  });

  test('401 calls the hook once and is not retried; public calls ignore it', () async {
    var hooks = 0;
    final http = FakeHttpClient((r) => FakeResponse.json({'title': 'no'}, status: 401));
    final c = buildClient(http, onUnauthorized: () => hooks++);
    await expectLater(c.getJson('/me'), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.unauthorized)));
    expect(hooks, 1);
    expect(http.requests.length, 1);
    await expectLater(c.getJson('/me', authenticated: false), throwsA(isA<ApiException>()));
    expect(hooks, 1);
  });

  test('times out a hung request', () async {
    final http = FakeHttpClient((r) => Completer<FakeResponse>().future);
    final c = buildClient(http, timeout: const Duration(milliseconds: 50));
    await expectLater(c.send('GET', '/x', retry: false), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.timeout)));
  });

  test('cancelling aborts the in-flight request', () async {
    final http = FakeHttpClient((r) => Completer<FakeResponse>().future);
    final cancel = CancelToken();
    final f = buildClient(http).send('GET', '/x', cancel: cancel);
    Timer(const Duration(milliseconds: 20), cancel.cancel);
    await expectLater(f, throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.cancelled)));
  });

  test('rejects an oversized body', () async {
    final http = FakeHttpClient((r) => FakeResponse(200, body: 'x' * 5000));
    await expectLater(buildClient(http).send('GET', '/x', maxBytes: 1000), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.tooLarge)));
  });

  test('a non-object JSON body is invalid', () async {
    final http = FakeHttpClient((r) => FakeResponse(200, body: '[1,2]'));
    await expectLater(buildClient(http).getJson('/x'), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.invalid)));
  });

  test('POST without retry is sent exactly once', () async {
    final http = FakeHttpClient((r) => FakeResponse(503));
    await expectLater(buildClient(http).send('POST', '/x', jsonBody: {'a': 1}, retry: false), throwsA(isA<ApiException>()));
    expect(http.requests.length, 1);
  });

  group('AppConfig', () {
    test('default servers are pisheyar.com then the fallback', () {
      expect(AppConfig.resolveBases('').map((u) => u.host), ['pisheyar.com', 'pisheyar.yaadestan.ir']);
    });
    test('dev override replaces the list, and plain http only when allowed', () {
      expect(AppConfig.resolveBases('https://dev.test').single.host, 'dev.test');
      expect(() => AppConfig.resolveBases('http://dev.test', allowInsecure: false), throwsStateError);
      expect(AppConfig.resolveBases('http://10.0.2.2:8080', allowInsecure: true).single.port, 8080);
    });
  });
}
