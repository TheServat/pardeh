import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:youtube_player_iframe/youtube_player_iframe.dart';

import 'player_port.dart';

/// The official YouTube IFrame player (package `youtube_player_iframe`). Nothing is downloaded or extracted: the video
/// plays inside YouTube's own embedded player with its own controls, and the app only reads its current time.
class YoutubePlayerPort implements PlayerPort {
  YoutubePlayerPort._(this._controller) {
    _valueSub = _controller.stream.listen(_onValue);
    _timer = Timer.periodic(const Duration(milliseconds: 250), (_) => _poll());
  }

  factory YoutubePlayerPort.create(String youtubeId, int startMs) {
    final controller = YoutubePlayerController.fromVideoId(
      videoId: youtubeId,
      startSeconds: startMs / 1000,
      params: const YoutubePlayerParams(
        showControls: false, // the app draws its own controls (auto-hiding, double-tap skip, loop) over the player
        showFullscreenButton: false, // the app has its own fullscreen so the subtitle overlay stays on top
        enableCaption: false, // YouTube's captions off: the user's own subtitles are drawn by the app
        strictRelatedVideos: true,
        playsInline: true,
      ),
    );
    return YoutubePlayerPort._(controller);
  }

  final YoutubePlayerController _controller;
  late final StreamSubscription<YoutubePlayerValue> _valueSub;
  late final Timer _timer;
  final ValueNotifier<PlayerSnapshot> _snapshot = ValueNotifier(const PlayerSnapshot());
  bool _polling = false;
  int _pollCount = 0;
  bool _disposed = false;

  @override
  ValueListenable<PlayerSnapshot> get snapshot => _snapshot;

  void _set(PlayerSnapshot s) {
    if (!_disposed) _snapshot.value = s;
  }

  void _onValue(YoutubePlayerValue v) {
    final state = v.playerState;
    _set(_snapshot.value.copyWith(
      playing: state == PlayerState.playing,
      ended: state == PlayerState.ended,
      failed: v.error != YoutubeError.none,
      ready: state != PlayerState.unknown,
      durationMs: (v.metaData.duration.inMilliseconds),
    ));
  }

  /// Polls the player clock. A poll still in flight skips the next tick so slow bridge calls never pile up.
  Future<void> _poll() async {
    if (_polling || _disposed) return;
    _polling = true;
    try {
      final seconds = await _controller.currentTime;
      if (!_disposed && seconds.isFinite) _set(_snapshot.value.copyWith(positionMs: (seconds * 1000).round()));
      // The buffered edge moves slowly: ask for it once a second, not on every tick.
      if (_pollCount++ % 4 == 0) {
        final fraction = await _controller.videoLoadedFraction;
        final duration = _snapshot.value.durationMs;
        if (!_disposed && duration > 0 && fraction.isFinite) _set(_snapshot.value.copyWith(bufferedMs: (fraction.clamp(0.0, 1.0) * duration).round()));
      }
    } on Object {
      // The bridge is not ready yet or was closed; the next tick retries.
    } finally {
      _polling = false;
    }
  }

  @override
  Widget buildView() => YoutubePlayer(controller: _controller, aspectRatio: 16 / 9, autoFullScreen: false, enableFullScreenOnVerticalDrag: false);

  @override
  Future<void> play() => _controller.playVideo();

  @override
  Future<void> pause() => _controller.pauseVideo();

  @override
  Future<void> seekToMs(int ms) => _controller.seekTo(seconds: ms / 1000, allowSeekAhead: true);

  @override
  Future<void> setSpeed(double speed) async {
    await _controller.setPlaybackRate(speed);
    _set(_snapshot.value.copyWith(speed: speed));
  }

  @override
  void dispose() {
    if (_disposed) return;
    _disposed = true;
    _timer.cancel();
    _valueSub.cancel();
    _controller.close();
    _snapshot.dispose();
  }
}
