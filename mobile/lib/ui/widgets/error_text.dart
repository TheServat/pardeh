import '../../core/net/api_exception.dart';
import '../l10n/app_localizations.dart';

/// User-facing message for an error. Server text is never shown.
String errorMessage(L10n l, Object error) {
  if (error is! ApiException) return l.errUnknown;
  return switch (error.kind) {
    ApiErrorKind.network => l.errNetwork,
    ApiErrorKind.timeout => l.errTimeout,
    ApiErrorKind.server => l.errServer,
    ApiErrorKind.rateLimited => l.errRateLimited,
    ApiErrorKind.invalid => l.errInvalid,
    ApiErrorKind.tooLarge => l.errTooLarge,
    ApiErrorKind.notFound => l.errNotFound,
    _ => l.errUnknown,
  };
}
