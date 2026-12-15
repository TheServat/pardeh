import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:http/http.dart' as http;

import 'api_exception.dart';
import 'cancel_token.dart';

/// A fully read response (body capped by the caller's limit).
class ApiResponse {
  const ApiResponse(this.status, this.headers, this.bodyBytes);

  final int status;
  final Map<String, String> headers;
  final List<int> bodyBytes;

  String get text => utf8.decode(bodyBytes, allowMalformed: true);

  /// Decodes a JSON object; anything else is an [ApiErrorKind.invalid] error (trust boundary).
  Map<String, dynamic> jsonObject() {
    try {
      final v = jsonDecode(text);
      if (v is Map<String, dynamic>) return v;
    } on FormatException {
      // fall through
    }
    throw const ApiException(ApiErrorKind.invalid);
  }
}

typedef TokenReader = Future<String?> Function();
typedef Sleeper = Future<void> Function(Duration d);

/// The only place that talks HTTP. Every call has a per-attempt timeout, bounded retries with full jitter, failover
/// from one server to the next, cancellation, a body size cap and a single 401 hook. TLS uses the system trust store
/// (the default `http.Client`); the bearer token is attached here and never logged.
class ApiClient {
  ApiClient({
    required this._client,
    required List<Uri> bases,
    required this._readToken,
    required this._onUnauthorized,
    this.timeout = const Duration(seconds: 15),
    this.maxAttempts = 3,
    this.baseDelay = const Duration(milliseconds: 400),
    this.maxDelay = const Duration(seconds: 5),
    Random? random,
    Sleeper? sleep,
  })  : assert(bases.isNotEmpty),
        _bases = bases,
        _random = random ?? Random(),
        _sleep = sleep ?? Future<void>.delayed;

  final http.Client _client;
  final List<Uri> _bases;
  final TokenReader _readToken;
  final void Function() _onUnauthorized;
  final Random _random;
  final Sleeper _sleep;
  final Duration timeout;
  final int maxAttempts;
  final Duration baseDelay;
  final Duration maxDelay;

  /// Index of the server that answered last; tried first next time so a blocked primary costs one timeout, not many.
  int _preferred = 0;

  static const int defaultMaxBytes = 2 * 1024 * 1024;

  /// Sends one logical request. Retries only network errors, timeouts, 429 and 502 to 504, and only when [retry] is
  /// true (idempotent calls: GET, or a POST that carries an idempotency key).
  Future<ApiResponse> send(
    String method,
    String path, {
    Map<String, String>? query,
    Object? jsonBody,
    Map<String, String>? headers,
    bool authenticated = true,
    bool retry = true,
    int maxBytes = defaultMaxBytes,
    Duration? timeoutOverride,
    CancelToken? cancel,
  }) async {
    final attempts = retry ? maxAttempts : 1;
    ApiException? last;
    for (var attempt = 0; attempt < attempts; attempt++) {
      if (cancel?.isCancelled ?? false) throw const ApiException(ApiErrorKind.cancelled);
      final index = (_preferred + attempt) % _bases.length;
      final ApiResponse res;
      try {
        res = await _once(method, _bases[index], path, query, jsonBody, headers, authenticated, maxBytes, timeoutOverride ?? timeout, cancel);
      } on ApiException catch (e) {
        if (!e.isTransient || attempt == attempts - 1) rethrow;
        last = e;
        await _pause(attempt, null, cancel);
        continue;
      }
      _preferred = index;
      if (res.status >= 200 && res.status < 300) return res;
      if (res.status == 401 && authenticated) {
        _onUnauthorized();
        throw ApiException(ApiErrorKind.unauthorized, status: 401, detail: _problem(res));
      }
      final err = _fromStatus(res);
      if (!_retryableStatus(res.status) || attempt == attempts - 1) throw err;
      last = err;
      await _pause(attempt, res.headers['retry-after'], cancel);
    }
    throw last ?? const ApiException(ApiErrorKind.other);
  }

  Future<Map<String, dynamic>> getJson(String path, {Map<String, String>? query, bool authenticated = true, CancelToken? cancel}) async =>
      (await send('GET', path, query: query, authenticated: authenticated, cancel: cancel)).jsonObject();

  Future<ApiResponse> _once(String method, Uri base, String path, Map<String, String>? query, Object? body, Map<String, String>? extra,
      bool authenticated, int maxBytes, Duration limit, CancelToken? cancel) async {
    final abort = Completer<void>();
    var timedOut = false;
    void abortNow() {
      if (!abort.isCompleted) abort.complete();
    }

    cancel?.whenCancelled.then((_) => abortNow());
    final timer = Timer(limit, () {
      timedOut = true;
      abortNow();
    });
    try {
      final uri = base.replace(path: '${base.path.replaceAll(RegExp(r'/+$'), '')}/api/v1$path', queryParameters: query);
      final req = http.AbortableRequest(method, uri, abortTrigger: abort.future);
      req.headers['User-Agent'] = 'OlyMobile/1.0';
      req.headers['Accept'] = 'application/json';
      if (extra != null) req.headers.addAll(extra);
      if (authenticated) {
        final token = await _readToken();
        if (token != null) req.headers['Authorization'] = 'Bearer $token';
      }
      if (body != null) {
        req.headers['Content-Type'] = 'application/json';
        req.body = jsonEncode(body);
      }
      final streamed = await _client.send(req);
      final declared = streamed.contentLength;
      if (declared != null && declared > maxBytes) {
        throw const ApiException(ApiErrorKind.tooLarge);
      }
      final bytes = <int>[];
      await for (final chunk in streamed.stream) {
        bytes.addAll(chunk);
        if (bytes.length > maxBytes) throw const ApiException(ApiErrorKind.tooLarge);
      }
      return ApiResponse(streamed.statusCode, streamed.headers, bytes);
    } on http.RequestAbortedException {
      throw ApiException(timedOut ? ApiErrorKind.timeout : ApiErrorKind.cancelled);
    } on ApiException {
      rethrow;
    } on Object {
      // A body read cut by the abort surfaces as a client error, so decide by the flags first.
      if (cancel?.isCancelled ?? false) throw const ApiException(ApiErrorKind.cancelled);
      if (timedOut) throw const ApiException(ApiErrorKind.timeout);
      throw const ApiException(ApiErrorKind.network);
    } finally {
      timer.cancel();
    }
  }

  static bool _retryableStatus(int s) => s == 429 || s == 502 || s == 503 || s == 504;

  /// Maps an error response to an exception. Hub errors are `application/problem+json` with an optional `error` code.
  static ApiException _fromStatus(ApiResponse r) {
    String? code;
    try {
      code = r.jsonObject()['error'] as String?;
    } on Object {
      code = null;
    }
    final kind = switch (r.status) {
      401 => ApiErrorKind.unauthorized,
      403 => ApiErrorKind.forbidden,
      404 => ApiErrorKind.notFound,
      409 => ApiErrorKind.conflict,
      429 => ApiErrorKind.rateLimited,
      >= 500 => ApiErrorKind.server,
      _ => ApiErrorKind.other,
    };
    return ApiException(kind, status: r.status, detail: _problem(r), code: code);
  }

  static String? _problem(ApiResponse r) {
    try {
      final j = r.jsonObject();
      return (j['detail'] ?? j['title']) as String?;
    } on Object {
      return null;
    }
  }

  /// Full jitter: wait a random time up to an exponentially growing cap. A server `Retry-After` (seconds) raises the floor.
  Future<void> _pause(int attempt, String? retryAfter, CancelToken? cancel) async {
    final cap = min(maxDelay.inMilliseconds, baseDelay.inMilliseconds * (1 << attempt));
    var ms = _random.nextInt(cap + 1);
    final secs = int.tryParse(retryAfter ?? '');
    if (secs != null) ms = max(ms, min(secs * 1000, maxDelay.inMilliseconds));
    await Future.any([_sleep(Duration(milliseconds: ms)), if (cancel != null) cancel.whenCancelled]);
    if (cancel?.isCancelled ?? false) throw const ApiException(ApiErrorKind.cancelled);
  }
}
