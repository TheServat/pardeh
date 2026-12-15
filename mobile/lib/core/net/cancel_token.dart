import 'dart:async';

/// Cooperative cancellation for one unit of work (a screen, a provider). Cancelling aborts in-flight HTTP requests.
class CancelToken {
  final Completer<void> _completer = Completer<void>();

  bool get isCancelled => _completer.isCompleted;

  /// Completes when [cancel] is called; used as the abort trigger of an HTTP request.
  Future<void> get whenCancelled => _completer.future;

  void cancel() {
    if (!_completer.isCompleted) _completer.complete();
  }
}
