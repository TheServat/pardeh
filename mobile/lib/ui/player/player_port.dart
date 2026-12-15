import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';

/// What the player reports. Position is milliseconds.
@immutable
class PlayerSnapshot {
  const PlayerSnapshot({this.positionMs = 0, this.durationMs = 0, this.playing = false, this.ended = false, this.failed = false, this.ready = false, this.speed = 1.0, this.bufferedMs = 0});

  final int positionMs;
  final int durationMs;
  final bool playing;
  final bool ended;

  /// The video cannot be played here (removed, private, embedding disabled).
  final bool failed;
  final bool ready;

  /// Playback rate (1.0 is normal).
  final double speed;

  /// How far the video is loaded, in milliseconds (0 when unknown).
  final int bufferedMs;

  PlayerSnapshot copyWith({int? positionMs, int? durationMs, bool? playing, bool? ended, bool? failed, bool? ready, double? speed, int? bufferedMs}) => PlayerSnapshot(
        positionMs: positionMs ?? this.positionMs,
        durationMs: durationMs ?? this.durationMs,
        playing: playing ?? this.playing,
        ended: ended ?? this.ended,
        failed: failed ?? this.failed,
        ready: ready ?? this.ready,
        speed: speed ?? this.speed,
        bufferedMs: bufferedMs ?? this.bufferedMs,
      );
}

/// The seam between the screen and the actual player, so widget tests can drive time and playback without a WebView.
abstract interface class PlayerPort {
  ValueListenable<PlayerSnapshot> get snapshot;

  /// The widget that renders the video (the official YouTube IFrame player in production).
  Widget buildView();

  Future<void> play();
  Future<void> pause();
  Future<void> seekToMs(int ms);
  Future<void> setSpeed(double speed);
  void dispose();
}

typedef PlayerPortFactory = PlayerPort Function(String youtubeId, int startMs);
