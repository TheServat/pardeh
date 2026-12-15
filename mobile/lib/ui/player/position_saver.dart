import 'dart:async';

/// Throttled position saving. Playback reports the time many times a second; this keeps only the latest value, writes
/// it locally every [saveEvery] while it changes, asks for a network sync at most every [syncEvery], and writes
/// immediately on [flush] (pause, leaving the screen, app to background). A plain debounce would never fire during
/// continuous playback, so this is throttle plus flush.
class PositionSaver {
  PositionSaver({required this.onSave, required this.onSync, this.saveEvery = const Duration(seconds: 10), this.syncEvery = const Duration(seconds: 30)});

  final Future<void> Function(int positionMs, int durationMs) onSave;
  final Future<void> Function() onSync;
  final Duration saveEvery;
  final Duration syncEvery;

  Timer? _timer;
  int _latestMs = 0;
  int _durationMs = 0;
  int? _savedMs;
  int _ticksSinceSync = 0;
  bool _disposed = false;

  /// Feed the current time. Cheap; safe to call at 4 Hz.
  void update(int positionMs, int durationMs) {
    if (_disposed) return;
    _latestMs = positionMs;
    if (durationMs > 0) _durationMs = durationMs;
    _timer ??= Timer.periodic(saveEvery, (_) => _tick());
  }

  Future<void> _saveIfChanged() async {
    if (_latestMs == _savedMs || _latestMs <= 0) return;
    _savedMs = _latestMs;
    await onSave(_latestMs, _durationMs);
  }

  Future<void> _tick() async {
    await _saveIfChanged();
    _ticksSinceSync++;
    if (_ticksSinceSync * saveEvery.inMilliseconds >= syncEvery.inMilliseconds) {
      _ticksSinceSync = 0;
      unawaited(onSync());
    }
  }

  /// Saves now and requests a sync.
  Future<void> flush() async {
    if (_disposed) return;
    await _saveIfChanged();
    _ticksSinceSync = 0;
    unawaited(onSync());
  }

  /// Final flush, then stop. The last position survives leaving the screen.
  Future<void> close() async {
    if (_disposed) return;
    await flush();
    _disposed = true;
    _timer?.cancel();
  }
}
