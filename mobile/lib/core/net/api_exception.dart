/// Why a call failed, in terms the UI can explain without parsing server text.
enum ApiErrorKind { network, timeout, unauthorized, forbidden, notFound, rateLimited, server, invalid, tooLarge, cancelled, conflict, other }

class ApiException implements Exception {
  const ApiException(this.kind, {this.status, this.detail, this.code});

  final ApiErrorKind kind;
  final int? status;

  /// Server-provided text for diagnostics only. Never shown raw and never contains tokens.
  final String? detail;

  /// Machine code from the Hub (`error`, for example `authorization_pending`).
  final String? code;

  /// True when retrying the same request later may succeed.
  bool get isTransient => kind == ApiErrorKind.network || kind == ApiErrorKind.timeout || kind == ApiErrorKind.server || kind == ApiErrorKind.rateLimited;

  @override
  String toString() => 'ApiException($kind, status: $status)';
}
