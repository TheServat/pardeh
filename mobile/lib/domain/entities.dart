/// One subtitle line. Times are milliseconds from the start of the video.
class Cue {
  const Cue(this.startMs, this.endMs, this.text);

  final int startMs;
  final int endMs;
  final String text;

  Map<String, Object> toJson() => {'s': startMs, 'e': endMs, 't': text};

  static Cue? fromJson(Object? j) {
    if (j is! Map) return null;
    final s = j['s'];
    final e = j['e'];
    final t = j['t'];
    if (s is! int || e is! int || t is! String) return null;
    return Cue(s, e, t);
  }
}

enum TrackSource { own, community }

/// A subtitle track a video offers (own private track or a community one). [id] is opaque to the UI.
class TrackRef {
  const TrackRef({required this.id, required this.language, this.source = TrackSource.own, this.label, this.ytId, this.hlc});

  /// Own tracks: the library `track_id` (for example `main`). Community tracks: the Hub track id.
  final String id;

  /// Own tracks: the YouTube video id the track belongs to (part of the library address).
  final String? ytId;

  /// Own tracks: clock stamp of the last write. A saved copy with the same stamp never needs downloading again.
  final String? hlc;

  /// Lower-case language code such as `en` or `fa` (a regional suffix such as `fa-yt` is kept).
  final String language;
  final TrackSource source;
  final String? label;

  String get baseLanguage => language.split(RegExp('[-_]')).first.toLowerCase();
}

/// A video in "my videos".
class VideoSummary {
  const VideoSummary({
    required this.ref,
    required this.youtubeId,
    required this.title,
    required this.durationS,
    required this.languages,
    required this.tracks,
    this.channel,
    this.thumbnailUrl,
    this.positionS = 0,
    this.watched = false,
    this.updatedAt,
  });

  /// The sync `video_ref`, for example `yt:dQw4w9WgXcQ`.
  final String ref;
  final String youtubeId;
  final String title;
  final String? channel;
  final double durationS;
  final String? thumbnailUrl;
  final List<String> languages;
  final List<TrackRef> tracks;
  final double positionS;
  final bool watched;
  final DateTime? updatedAt;

  /// Fraction watched in [0, 1].
  double get progress => watched ? 1 : (durationS <= 0 ? 0 : (positionS / durationS).clamp(0, 1).toDouble());

  VideoSummary withPosition(double positionS, bool watched) => VideoSummary(
        ref: ref,
        youtubeId: youtubeId,
        title: title,
        durationS: durationS,
        languages: languages,
        tracks: tracks,
        channel: channel,
        thumbnailUrl: thumbnailUrl,
        positionS: positionS,
        watched: watched,
        updatedAt: updatedAt,
      );
}

/// What "my videos" shows and where it came from.
class VideoList {
  const VideoList(this.videos, {this.fromCache = false, this.fetchedAt});

  final List<VideoSummary> videos;

  /// True when the network failed and this is the saved copy.
  final bool fromCache;
  final DateTime? fetchedAt;
}

class AuthUser {
  const AuthUser({required this.id, required this.name, this.email});

  final int id;
  final String name;
  final String? email;
}

/// A started device login: show [userCode], open [verificationUri], poll with [deviceCode].
class DeviceCode {
  const DeviceCode({required this.deviceCode, required this.userCode, required this.verificationUri, required this.expiresIn, required this.interval});

  final String deviceCode;
  final String userCode;
  final Uri verificationUri;
  final Duration expiresIn;
  final Duration interval;
}

enum SubtitleMode { dual, en, fa, off }

/// How subtitles are drawn over the video: on a dark box, a softer translucent box, or as bare text with a shadow.
enum SubtitleStyle { box, soft, shadow }

/// Subtitle presentation preferences, persisted on the device.
class SubtitlePrefs {
  const SubtitlePrefs({this.mode = SubtitleMode.dual, this.textScale = 1.0, this.bottomFraction = 0.14, this.style = SubtitleStyle.box});

  final SubtitleMode mode;
  final SubtitleStyle style;

  /// Multiplier for the base font size, clamped to [minScale, maxScale].
  final double textScale;

  /// Distance of the subtitle block from the bottom of the video as a fraction of its height.
  final double bottomFraction;

  static const double minScale = 0.7;
  static const double maxScale = 2.0;
  static const double minBottom = 0.02;
  static const double maxBottom = 0.6;

  SubtitlePrefs copyWith({SubtitleMode? mode, SubtitleStyle? style, double? textScale, double? bottomFraction}) => SubtitlePrefs(
        mode: mode ?? this.mode,
        style: style ?? this.style,
        textScale: (textScale ?? this.textScale).clamp(minScale, maxScale).toDouble(),
        bottomFraction: (bottomFraction ?? this.bottomFraction).clamp(minBottom, maxBottom).toDouble(),
      );

  Map<String, Object> toJson() => {'mode': mode.name, 'scale': textScale, 'bottom': bottomFraction, 'style': style.name};

  /// Tolerant decode: unknown or invalid values fall back to defaults.
  factory SubtitlePrefs.fromJson(Object? j) {
    if (j is! Map) return const SubtitlePrefs();
    final mode = SubtitleMode.values.where((m) => m.name == j['mode']).firstOrNull ?? SubtitleMode.dual;
    final scale = j['scale'];
    final bottom = j['bottom'];
    final style = SubtitleStyle.values.where((m) => m.name == j['style']).firstOrNull ?? SubtitleStyle.box;
    return const SubtitlePrefs().copyWith(mode: mode, style: style, textScale: scale is num ? scale.toDouble() : null, bottomFraction: bottom is num ? bottom.toDouble() : null);
  }
}

/// Cues of one video, by language. A missing language is an empty list.
class SubtitleSet {
  const SubtitleSet({this.en = const [], this.fa = const [], this.fromCommunity = false});

  final List<Cue> en;
  final List<Cue> fa;
  final bool fromCommunity;

  bool get isEmpty => en.isEmpty && fa.isEmpty;
}

/// A dictionary entry for a tapped subtitle word.
class WordMeaning {
  const WordMeaning({required this.word, required this.meaning, this.partOfSpeech, this.example, this.phonetic});

  final String word;
  final String meaning;
  final String? partOfSpeech;
  final String? example;
  final String? phonetic;
}
