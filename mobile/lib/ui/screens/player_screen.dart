import 'dart:async';
import 'dart:math';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../domain/cue_lookup.dart';
import '../../domain/entities.dart';
import '../l10n/app_localizations.dart';
import '../widgets/bidi.dart';
import '../widgets/format.dart';
import '../layout/adaptive.dart';
import '../player/player_controls.dart';
import '../player/player_port.dart';
import '../player/position_saver.dart';
import '../player/subtitle_overlay.dart';
import '../player/subtitle_sheets.dart';
import '../player/transcript_sheet.dart';
import '../player/word_card.dart';
import '../providers.dart';
import '../widgets/error_text.dart';
import '../widgets/motion.dart';
import '../widgets/oly_widgets.dart';
import '../widgets/thumbnail.dart';

/// Plays a video with the official YouTube player and draws the user's subtitles on top.
class PlayerScreen extends ConsumerStatefulWidget {
  /// [embedded]: shown inside another screen (the wide master-detail layout), without its own Scaffold and app bar.
  /// [fullBleed] / [onFullBleed]: that host's fullscreen switch, used instead of rotating the device.
  const PlayerScreen({super.key, required this.video, this.embedded = false, this.fullBleed = false, this.onFullBleed});

  final VideoSummary video;
  final bool embedded;
  final bool fullBleed;
  final ValueChanged<bool>? onFullBleed;

  @override
  ConsumerState<PlayerScreen> createState() => _PlayerScreenState();
}

class _PlayerScreenState extends ConsumerState<PlayerScreen> with WidgetsBindingObserver {
  late final PlayerPort _port;
  late final PositionSaver _saver;
  late final ProviderContainer _container;
  bool _wasPlaying = false;
  bool _watched = false;
  bool _controlsVisible = true;
  Timer? _hideTimer;
  Timer? _flashTimer;
  int _flash = 0; // -1 / 1: which side just skipped 10 s
  int _flashSeq = 0; // restarts the ripple on every skip, also repeated ones on the same side
  bool _locked = false;
  bool _sidePanel = false; // transcript beside the video while the video is alone on screen
  int? _abA;
  int? _abB;
  List<int> _notches = const [];
  List<Cue>? _notchSource;
  Cue? _loop;
  bool? _lastImmersive;
  final GlobalKey _stageKey = GlobalKey(); // keeps the player view alive when rotation moves it in the tree
  final FocusNode _surfaceFocus = FocusNode(debugLabel: 'player surface');
  final FocusNode _playFocus = FocusNode(debugLabel: 'play button');
  final FocusNode _seekFocus = FocusNode(debugLabel: 'seek bar');
  final FocusNode _wordsFocus = FocusNode(canRequestFocus: false, debugLabel: 'subtitle words');
  SubtitleSet _subs = const SubtitleSet();
  SubtitlePrefs _prefs = const SubtitlePrefs();

  VideoSummary get video => widget.video;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _container = ProviderScope.containerOf(context, listen: false);
    final saved = ref.read(positionsProvider).value?[video.ref];
    final startS = saved?.positionS ?? video.positionS;
    _watched = saved?.watched ?? video.watched;
    _port = ref.read(playerPortFactoryProvider)(video.youtubeId, _startMs(startS));
    _saver = PositionSaver(onSave: _save, onSync: _sync);
    _port.snapshot.addListener(_onSnapshot);
    _scheduleHide();
  }

  /// Resume slightly before the saved point; a finished or nearly finished video restarts.
  int _startMs(double seconds) {
    final nearEnd = video.durationS > 0 && seconds >= video.durationS - 5;
    return seconds < 3 || nearEnd ? 0 : ((seconds - 2) * 1000).round();
  }

  // ---- playback events ----

  void _onSnapshot() {
    final s = _port.snapshot.value;
    final duration = s.durationMs > 0 ? s.durationMs : (video.durationS * 1000).round();
    if (s.playing) _saver.update(s.positionMs, duration);
    if (_wasPlaying && !s.playing) {
      unawaited(_saver.flush()); // paused, ended or buffering stop
      _showControls();
    }
    if (!_wasPlaying && s.playing) _scheduleHide();
    _wasPlaying = s.playing;
    final loop = _loop;
    // Loop practice: when the line has played, jump back to its start.
    if (loop != null && s.playing && s.positionMs >= loop.endMs) _port.seekToMs(loop.startMs);
    final a = _abA, b = _abB;
    if (loop == null && a != null && b != null && s.playing && s.positionMs >= b) _port.seekToMs(a);
  }

  Future<void> _save(int positionMs, int durationMs) {
    final dur = durationMs > 0 ? durationMs / 1000 : video.durationS;
    _watched = _watched || (dur > 0 && positionMs / 1000 >= dur * 0.9);
    return _guarded(() => _container.read(positionsProvider.notifier).save(videoRef: video.ref, positionS: positionMs / 1000, watched: _watched, durationS: dur > 0 ? dur : null));
  }

  Future<void> _sync() => _guarded(() => _container.read(positionsProvider.notifier).syncNow());

  /// The screen can outlive its providers (sign-out rebuilds them) or close after the scope; saving is then moot.
  Future<void> _guarded(Future<void> Function() job) async {
    try {
      await job();
    } on StateError {
      // Provider scope already disposed.
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused) unawaited(_saver.flush());
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _hideTimer?.cancel();
    _flashTimer?.cancel();
    _surfaceFocus.dispose();
    _playFocus.dispose();
    _seekFocus.dispose();
    _wordsFocus.dispose();
    _port.snapshot.removeListener(_onSnapshot);
    unawaited(_saver.close());
    _port.dispose();
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
    SystemChrome.setPreferredOrientations(DeviceOrientation.values);
    super.dispose();
  }

  // ---- controls ----

  void _showControls() {
    if (!_controlsVisible) setState(() => _controlsVisible = true);
    _scheduleHide();
  }

  /// Controls fade out after a few seconds of playback; they stay while paused.
  void _scheduleHide() {
    _hideTimer?.cancel();
    _hideTimer = Timer(const Duration(seconds: 3), () {
      if (mounted && _port.snapshot.value.playing && _controlsVisible) _hideControls();
    });
  }

  void _hideControls() {
    setState(() => _controlsVisible = false);
    _surfaceFocus.requestFocus(); // a hidden control must not keep the remote's focus
  }

  void _toggleControls() {
    if (_controlsVisible) {
      _hideControls();
      _hideTimer?.cancel();
    } else {
      _showControls();
    }
  }

  void _togglePlay() {
    Haptics.light();
    _port.snapshot.value.playing ? _port.pause() : _port.play();
  }

  void _seekRelative(int deltaMs) {
    final s = _port.snapshot.value;
    final max = s.durationMs > 0 ? s.durationMs : 1 << 30;
    _port.seekToMs((s.positionMs + deltaMs).clamp(0, max));
    Haptics.select();
    _flashTimer?.cancel();
    setState(() {
      _flash = deltaMs < 0 ? -1 : 1;
      _flashSeq++;
    });
    _flashTimer = Timer(const Duration(milliseconds: 700), () {
      if (mounted) setState(() => _flash = 0);
    });
  }

  /// Double tap: left third skips back, right third forward, the middle toggles play.
  void _onDoubleTap(Offset local, double width) {
    if (local.dx < width / 3) {
      _seekRelative(-10000);
    } else if (local.dx > width * 2 / 3) {
      _seekRelative(10000);
    } else {
      _togglePlay();
    }
  }

  List<Cue> get _primaryCues => switch (_prefs.mode) {
        SubtitleMode.fa => _subs.fa.isNotEmpty ? _subs.fa : _subs.en,
        _ => _subs.en.isNotEmpty ? _subs.en : _subs.fa,
      };

  /// Swipe on the subtitles: previous or next line. While looping, the loop follows to the new line.
  void _onLineSwipe(int direction) {
    final cues = _primaryCues;
    final target = lineSeekTarget(cues, _port.snapshot.value.positionMs, direction);
    if (target == null) return;
    Haptics.select();
    _port.seekToMs(target);
    if (_loop != null) setState(() => _loop = cueAtOrBefore(cues, target));
  }

  void _toggleLoop() {
    Haptics.medium();
    if (_loop != null) {
      setState(() => _loop = null);
      return;
    }
    final cue = cueAtOrBefore(_primaryCues, _port.snapshot.value.positionMs);
    if (cue != null) {
      setState(() {
        _loop = cue;
        _abA = _abB = null;
      });
    }
  }

  Future<void> _onWord(WordTap tap) async {
    Haptics.light();
    final wasPlaying = _port.snapshot.value.playing;
    _port.pause();
    await showOlySheet<void>(
      context,
      (c) => WordCard(
        tap: tap,
        onClose: () => Navigator.pop(c),
        onLoop: () {
          Navigator.pop(c);
          _toggleLoop();
        },
      ),
      maxWidth: 560,
    );
    if (mounted && wasPlaying && _loop == null) _port.play(); // closing the card resumes what was playing
  }

  bool _alone = false;

  /// A sheet, or (video alone on screen) the panel that slides in beside the video.
  void _openTranscript() {
    if (_alone) {
      setState(() => _sidePanel = !_sidePanel);
    } else {
      showTranscript(context, subtitles: _subs, snapshot: _port.snapshot, onSeek: _seekFromTranscript);
    }
  }

  void _seekFromTranscript(int ms) {
    _port.seekToMs(ms);
    if (_loop != null) setState(() => _loop = cueAtOrBefore(_primaryCues, ms));
  }

  // ---- tools: speed, A-B repeat, lock ----

  void _setSpeed(double v) {
    Haptics.select();
    _port.setSpeed(v);
  }

  /// A-B repeat in three taps: set A, set B (repeats from then on), clear.
  void _toggleAb() {
    Haptics.medium();
    final pos = _port.snapshot.value.positionMs;
    setState(() {
      if (_abA == null) {
        _abA = pos;
        _loop = null;
      } else if (_abB == null) {
        if (pos - _abA! < 500) {
          _abA = null; // B must come after A; start over rather than loop a blink
        } else {
          _abB = pos;
        }
      } else {
        _abA = _abB = null;
      }
    });
  }

  void _lock() {
    Haptics.medium();
    setState(() => _locked = true);
    _scheduleHide();
  }

  void _unlock() {
    Haptics.medium();
    setState(() => _locked = false);
    _showControls();
  }

  void _openYouTube() => launchUrl(Uri.https('www.youtube.com', '/watch', {'v': video.youtubeId}), mode: LaunchMode.externalApplication);

  void _openTools({required bool inlineTranscript}) {
    _showControls();
    showPlayerTools(
      context,
      PlayerToolsConfig(
        snapshot: _port.snapshot,
        onSpeed: _setSpeed,
        looping: _loop != null,
        onLoop: _toggleLoop,
        abStage: _abA == null ? 0 : (_abB == null ? 1 : 2),
        onAb: _toggleAb,
        onLock: _lock,
        onCommunity: () => showSourcePicker(context, video),
        onOpenYouTube: _openYouTube,
        onTranscript: inlineTranscript ? null : _openTranscript,
      ),
    );
  }

  /// Scene breaks: gaps of eight seconds or more between lines, marked on the seek bar.
  List<int> _notchesFor(List<Cue> cues) {
    if (identical(cues, _notchSource)) return _notches;
    _notchSource = cues;
    final out = <int>[];
    for (var i = 1; i < cues.length; i++) {
      if (cues[i].startMs - cues[i - 1].endMs >= 8000) out.add(cues[i].startMs);
    }
    return _notches = out;
  }

  /// Immersive while the video is alone on screen, normal bars otherwise.
  void _applyChrome(bool immersive) {
    if (_lastImmersive == immersive) return;
    _lastImmersive = immersive;
    WidgetsBinding.instance.addPostFrameCallback((_) => SystemChrome.setEnabledSystemUIMode(immersive ? SystemUiMode.immersiveSticky : SystemUiMode.edgeToEdge));
  }

  /// Phones rotate; a wide layout (embedded) asks its host to give the video the whole window.
  Future<void> _toggleFullscreen(bool isLandscape) async {
    Haptics.select();
    if (widget.onFullBleed != null) {
      widget.onFullBleed!(!widget.fullBleed);
      return;
    }
    await SystemChrome.setPreferredOrientations(isLandscape ? const [DeviceOrientation.portraitUp] : const [DeviceOrientation.landscapeLeft, DeviceOrientation.landscapeRight]);
    await Future<void>.delayed(const Duration(milliseconds: 600));
    await SystemChrome.setPreferredOrientations(DeviceOrientation.values);
  }

  // ---- remote control and keyboard ----

  /// Arrow keys while the video surface itself has focus: left and right skip, up and down move into the controls or
  /// the subtitle words. Once a button has focus the normal directional focus traversal takes over.
  KeyEventResult _onSurfaceKey(FocusNode node, KeyEvent e) {
    if (e is! KeyDownEvent) return KeyEventResult.ignored;
    final k = e.logicalKey;
    if (k == LogicalKeyboardKey.arrowLeft) {
      _showControls();
      _seekRelative(-10000);
      return KeyEventResult.handled;
    }
    if (k == LogicalKeyboardKey.arrowRight) {
      _showControls();
      _seekRelative(10000);
      return KeyEventResult.handled;
    }
    if (k == LogicalKeyboardKey.arrowUp || k == LogicalKeyboardKey.arrowDown) {
      _showControls();
      // Down goes to the subtitle words when a line is showing (tap a word with select), otherwise, and for up, to the controls.
      final word = k == LogicalKeyboardKey.arrowDown ? _wordsFocus.descendants.where((n) => n.canRequestFocus).firstOrNull : null;
      (word ?? _playFocus).requestFocus();
      return KeyEventResult.handled;
    }
    if (k == LogicalKeyboardKey.select || k == LogicalKeyboardKey.enter || k == LogicalKeyboardKey.numpadEnter) {
      _togglePlay();
      _showControls();
      return KeyEventResult.handled;
    }
    return KeyEventResult.ignored;
  }

  Map<ShortcutActivator, Intent> get _mediaKeys => const {
        SingleActivator(LogicalKeyboardKey.mediaPlayPause): _PlayPauseIntent(),
        SingleActivator(LogicalKeyboardKey.mediaPlay): _PlayPauseIntent(play: true),
        SingleActivator(LogicalKeyboardKey.mediaPause): _PlayPauseIntent(play: false),
        SingleActivator(LogicalKeyboardKey.mediaFastForward): _SeekIntent(10000),
        SingleActivator(LogicalKeyboardKey.mediaRewind): _SeekIntent(-10000),
        SingleActivator(LogicalKeyboardKey.mediaTrackNext): _LineIntent(1),
        SingleActivator(LogicalKeyboardKey.mediaTrackPrevious): _LineIntent(-1),
      };

  Map<Type, Action<Intent>> get _mediaActions => {
        _PlayPauseIntent: CallbackAction<_PlayPauseIntent>(onInvoke: (i) {
          final playing = _port.snapshot.value.playing;
          if (i.play == null || i.play != playing) _togglePlay();
          _showControls();
          return null;
        }),
        _SeekIntent: CallbackAction<_SeekIntent>(onInvoke: (i) {
          _seekRelative(i.deltaMs);
          _showControls();
          return null;
        }),
        _LineIntent: CallbackAction<_LineIntent>(onInvoke: (i) {
          _onLineSwipe(i.direction);
          return null;
        }),
      };


  // ---- layout ----

  Widget _stage({required bool landscape, required bool tv, required bool inlineTranscript}) => _Stage(
        key: _stageKey,
        port: _port,
        surfaceFocus: _surfaceFocus,
        playFocus: _playFocus,
        seekFocus: _seekFocus,
        wordsFocus: _wordsFocus,
        onSurfaceKey: _onSurfaceKey,
        subtitles: _subs,
        prefs: _prefs,
        extraScale: tv ? 1.4 : 1,
        thumbnailUrl: video.thumbnailUrl,
        heroTag: thumbTag(video.ref),
        videoId: video.youtubeId,
        title: video.title,
        controlsVisible: _controlsVisible,
        landscape: landscape,
        looping: _loop != null,
        locked: _locked,
        flash: _flash,
        flashSeq: _flashSeq,
        notches: _notchesFor(_primaryCues),
        markerA: _abA,
        markerB: _abB,
        onTap: _toggleControls,
        onDoubleTap: _locked ? (_, _) {} : _onDoubleTap,
        onWord: _onWord,
        onLineSwipe: _onLineSwipe,
        onBack: widget.embedded ? (widget.fullBleed ? () => widget.onFullBleed?.call(false) : null) : () => Navigator.of(context).maybePop(),
        onTogglePlay: _togglePlay,
        onSeekRelative: _seekRelative,
        onSeek: (ms) {
          _port.seekToMs(ms);
          if (_loop != null) setState(() => _loop = cueAtOrBefore(_primaryCues, ms));
        },
        onFullscreen: () => _toggleFullscreen(landscape),
        onSubtitles: () => showSubtitleSettings(context),
        onTools: () => _openTools(inlineTranscript: inlineTranscript),
        onSpeed: () => showSpeedSheet(context, _port.snapshot, _setSpeed),
        onLoop: _toggleLoop,
        onPrevLine: () => _onLineSwipe(-1),
        onNextLine: () => _onLineSwipe(1),
        onUnlock: _unlock,
        onInteract: _showControls,
      );

  /// Title, mode switcher, quick actions and the transcript under (portrait) or beside (wide) the video.
  Widget _panel(AsyncValue<SubtitleSet> subsAsync, {bool transcript = true}) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final speed = _port.snapshot.value.speed;
    final header = Padding(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        ContentText(video.title, style: t.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800), maxLines: 2, overflow: TextOverflow.ellipsis),
        const SizedBox(height: 6),
        Wrap(spacing: 10, runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
          if (video.channel != null) ContentText(video.channel!, style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant)),
          if (video.languages.isNotEmpty) BadgeGroup(labels: video.languages.take(3).toList()),
          _SubtitleStatus(subs: subsAsync, video: video),
        ]),
        const SizedBox(height: 12),
        const SubtitleModePill(),
        const SizedBox(height: 10),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(children: [
            _QuickAction(icon: Icons.tune_rounded, label: l.subtitleSettings, onTap: () => showSubtitleSettings(context)),
            _QuickAction(icon: Icons.repeat_one_rounded, label: _loop != null ? l.stopLoop : l.loopLine, active: _loop != null, onTap: _toggleLoop),
            _QuickAction(icon: Icons.speed_rounded, label: localizeDigits('${l.playbackSpeed} ${speed == speed.roundToDouble() ? speed.toStringAsFixed(0) : speed}×', l.localeName), active: speed != 1, onTap: () => showSpeedSheet(context, _port.snapshot, _setSpeed)),
            _QuickAction(icon: Icons.groups_outlined, label: l.communitySubtitles, onTap: () => showSourcePicker(context, video)),
            if (!transcript) _QuickAction(icon: Icons.subject_rounded, label: l.transcript, onTap: _openTranscript),
          ]),
        ),
      ]),
    );
    return LayoutBuilder(builder: (context, c) {
      if (!transcript) return SingleChildScrollView(child: header);
      return Column(children: [
        ConstrainedBox(constraints: BoxConstraints(maxHeight: c.maxHeight * 0.55), child: SingleChildScrollView(child: header)),
        Expanded(child: TranscriptView(lines: buildTranscript(_subs), snapshot: _port.snapshot, onSeek: _seekFromTranscript)),
      ]);
    });
  }

  @override
  Widget build(BuildContext context) {
    final subsAsync = ref.watch(subtitlesProvider(SubtitlesRequest(video)));
    _subs = subsAsync.value ?? _subs;
    _prefs = ref.watch(subtitlePrefsProvider).value ?? const SubtitlePrefs();
    final tv = ref.watch(isTvProvider);
    final mq = MediaQuery.of(context);
    final phoneLandscape = !widget.embedded && mq.size.width > mq.size.height && mq.size.height < 500;
    final content = LayoutBuilder(builder: (context, c) {
      final landscape = c.maxWidth > c.maxHeight;
      final alone = widget.fullBleed || phoneLandscape;
      _alone = alone;
      _applyChrome(alone);
      // The video alone: a phone held sideways, or a host's fullscreen. The transcript slides in beside it on demand.
      if (alone) {
        final side = min(360.0, c.maxWidth * 0.42);
        return Row(children: [
          Expanded(child: Center(child: _stage(landscape: true, tv: tv, inlineTranscript: false))),
          AnimatedContainer(
            duration: motion(context, const Duration(milliseconds: 380)),
            curve: OlyCurves.ease,
            width: _sidePanel ? side : 0,
            child: ClipRect(
              child: OverflowBox(
                alignment: AlignmentDirectional.centerStart,
                minWidth: side,
                maxWidth: side,
                child: ColoredBox(color: Theme.of(context).colorScheme.surface, child: _sidePanel ? SafeArea(child: TranscriptView(lines: buildTranscript(_subs), snapshot: _port.snapshot, onSeek: _seekFromTranscript)) : const SizedBox.shrink()),
              ),
            ),
          ),
        ]);
      }
      // Wide and landscape: video left, transcript and options right.
      if (c.maxWidth >= 720 && landscape) {
        return Row(children: [
          Expanded(flex: 3, child: Center(child: _stage(landscape: false, tv: tv, inlineTranscript: true))),
          const VerticalDivider(width: 1),
          SizedBox(width: min(420.0, c.maxWidth * 0.34), child: FocusTraversalGroup(child: _panel(subsAsync))),
        ]);
      }
      // Portrait: video on top (under the status bar), transcript and options below it.
      return Column(children: [
        if (!widget.embedded) ColoredBox(color: Colors.black, child: SizedBox(height: mq.padding.top, width: double.infinity)),
        _stage(landscape: false, tv: tv, inlineTranscript: true),
        Expanded(child: FocusTraversalGroup(child: _panel(subsAsync))),
      ]);
    });
    final body = Shortcuts(
      shortcuts: _mediaKeys,
      child: Actions(
        actions: _mediaActions,
        child: PopScope(
          canPop: !(widget.embedded && widget.fullBleed),
          onPopInvokedWithResult: (didPop, _) {
            if (!didPop) widget.onFullBleed?.call(false); // Back leaves fullscreen first
          },
          child: content,
        ),
      ),
    );
    if (widget.embedded) return ColoredBox(color: widget.fullBleed ? Colors.black : Theme.of(context).scaffoldBackgroundColor, child: body);
    return Scaffold(
      backgroundColor: phoneLandscape ? Colors.black : null,
      body: AnnotatedRegion<SystemUiOverlayStyle>(value: SystemUiOverlayStyle.light, child: SafeArea(top: false, child: body)),
    );
  }
}

class _PlayPauseIntent extends Intent {
  const _PlayPauseIntent({this.play});

  /// null toggles, true plays, false pauses.
  final bool? play;
}

class _SeekIntent extends Intent {
  const _SeekIntent(this.deltaMs);

  final int deltaMs;
}

class _LineIntent extends Intent {
  const _LineIntent(this.direction);

  final int direction;
}

class _QuickAction extends StatelessWidget {
  const _QuickAction({required this.icon, required this.label, required this.onTap, this.active = false});

  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final bool active;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Padding(
      padding: const EdgeInsetsDirectional.only(end: 8),
      child: Pressable(
        radius: 24,
        onTap: () {
          Haptics.select();
          onTap();
        },
        semanticLabel: label,
        child: Ink(
          decoration: BoxDecoration(color: active ? t.colorScheme.secondary.withValues(alpha: 0.2) : t.colorScheme.surfaceContainerHighest, borderRadius: BorderRadius.circular(24), border: Border.all(color: active ? t.colorScheme.secondary : Colors.transparent)),
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 44),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14),
              child: Row(mainAxisSize: MainAxisSize.min, children: [
                Icon(icon, size: 20, color: active ? t.colorScheme.secondary : t.colorScheme.primary),
                const SizedBox(width: 8),
                Text(label, style: t.textTheme.labelLarge),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}

/// The video with its layers, bottom to top: thumbnail (Hero target), player, gestures, controls, subtitles, skip ripple.
/// Sized by the 16:9 video box, so the subtitle position is a fraction of the video height.
class _Stage extends StatelessWidget {
  const _Stage({
    super.key,
    required this.port,
    required this.surfaceFocus,
    required this.playFocus,
    required this.seekFocus,
    required this.wordsFocus,
    required this.onSurfaceKey,
    required this.extraScale,
    required this.subtitles,
    required this.prefs,
    required this.thumbnailUrl,
    required this.heroTag,
    required this.videoId,
    required this.title,
    required this.controlsVisible,
    required this.landscape,
    required this.looping,
    required this.locked,
    required this.flash,
    required this.flashSeq,
    required this.notches,
    required this.markerA,
    required this.markerB,
    required this.onTap,
    required this.onDoubleTap,
    required this.onWord,
    required this.onLineSwipe,
    required this.onBack,
    required this.onTogglePlay,
    required this.onSeekRelative,
    required this.onSeek,
    required this.onFullscreen,
    required this.onSubtitles,
    required this.onTools,
    required this.onSpeed,
    required this.onLoop,
    required this.onPrevLine,
    required this.onNextLine,
    required this.onUnlock,
    required this.onInteract,
  });

  final PlayerPort port;
  final FocusNode surfaceFocus;
  final FocusNode playFocus;
  final FocusNode seekFocus;
  final FocusNode wordsFocus;
  final KeyEventResult Function(FocusNode, KeyEvent) onSurfaceKey;
  final double extraScale;
  final SubtitleSet subtitles;
  final SubtitlePrefs prefs;
  final String? thumbnailUrl;
  final String heroTag;
  final String videoId;
  final String title;
  final bool controlsVisible;
  final bool landscape;
  final bool looping;
  final bool locked;
  final int flash;
  final int flashSeq;
  final List<int> notches;
  final int? markerA;
  final int? markerB;
  final VoidCallback onTap;
  final void Function(Offset local, double width) onDoubleTap;
  final ValueChanged<WordTap> onWord;
  final ValueChanged<int> onLineSwipe;
  final VoidCallback? onBack;
  final VoidCallback onTogglePlay;
  final ValueChanged<int> onSeekRelative;
  final ValueChanged<int> onSeek;
  final VoidCallback onFullscreen;
  final VoidCallback onSubtitles;
  final VoidCallback onTools;
  final VoidCallback onSpeed;
  final VoidCallback onLoop;
  final VoidCallback onPrevLine;
  final VoidCallback onNextLine;
  final VoidCallback onUnlock;
  final VoidCallback onInteract;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    return LayoutBuilder(builder: (context, c) {
      // Fit a 16:9 box into the space given, whichever side limits it.
      final width = min(c.maxWidth, c.hasBoundedHeight ? c.maxHeight * 16 / 9 : c.maxWidth);
      return SizedBox(
        width: width,
        height: width * 9 / 16,
        child: ColoredBox(
          color: Colors.black,
          child: ValueListenableBuilder<PlayerSnapshot>(
            valueListenable: port.snapshot,
            builder: (context, s, _) => Stack(children: [
              // Own layer for the video: it repaints constantly and must not drag the controls and subtitles along.
              Positioned.fill(child: RepaintBoundary(child: Hero(tag: heroTag, child: Thumbnail(url: thumbnailUrl)))),
              // The WebView must never take touches or remote focus: the app's own layers drive the player.
              Positioned.fill(child: RepaintBoundary(child: ExcludeFocus(child: IgnorePointer(child: port.buildView())))),
              if (s.failed)
                Positioned.fill(child: _Unavailable(videoId: videoId, text: l.playerUnavailable, action: l.openInYouTube))
              else ...[
                Positioned.fill(child: Focus(focusNode: surfaceFocus, autofocus: true, onKeyEvent: onSurfaceKey, child: _GestureLayer(width: width, onTap: onTap, onDoubleTap: onDoubleTap))),
                Positioned.fill(
                  child: ExcludeFocus(
                    excluding: !controlsVisible,
                    child: PlayerControls(
                      playFocus: playFocus,
                      seekFocus: seekFocus,
                      visible: controlsVisible,
                      snapshot: s,
                      landscape: landscape,
                      looping: looping,
                      locked: locked,
                      title: title,
                      notches: notches,
                      markerA: markerA,
                      markerB: markerB,
                      onBack: onBack,
                      onTogglePlay: onTogglePlay,
                      onSeekRelative: onSeekRelative,
                      onSeek: onSeek,
                      onFullscreen: onFullscreen,
                      onSubtitles: onSubtitles,
                      onTools: onTools,
                      onSpeed: onSpeed,
                      onLoop: onLoop,
                      onPrevLine: onPrevLine,
                      onNextLine: onNextLine,
                      onUnlock: onUnlock,
                      onInteract: onInteract,
                    ),
                  ),
                ),
                Positioned.fill(child: Focus(focusNode: wordsFocus, child: SubtitleOverlay(extraScale: extraScale, lift: controlsVisible && !locked ? 52 : 0, subtitles: subtitles, prefs: prefs, positionMs: s.positionMs, onWordTap: onWord, onLineSwipe: onLineSwipe))),
                Positioned.fill(child: IgnorePointer(child: _SkipRipple(side: flash, seq: flashSeq))),
              ],
            ]),
          ),
        ),
      );
    });
  }
}

/// Catches taps on the video: one tap shows or hides the controls, a double tap skips or toggles play.
class _GestureLayer extends StatefulWidget {
  const _GestureLayer({required this.width, required this.onTap, required this.onDoubleTap});

  final double width;
  final VoidCallback onTap;
  final void Function(Offset local, double width) onDoubleTap;

  @override
  State<_GestureLayer> createState() => _GestureLayerState();
}

class _GestureLayerState extends State<_GestureLayer> {
  Offset _last = Offset.zero;

  @override
  Widget build(BuildContext context) => GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: widget.onTap,
        onDoubleTapDown: (d) => _last = d.localPosition,
        onDoubleTap: () => widget.onDoubleTap(_last, widget.width),
      );
}

/// Double-tap skip feedback: a soft half-disc ripple on the side that skipped, with chevrons and "10 s". Restarts for
/// every skip ([seq] is its key); nothing is drawn when [side] is 0.
class _SkipRipple extends StatefulWidget {
  const _SkipRipple({required this.side, required this.seq});

  final int side;
  final int seq;

  @override
  State<_SkipRipple> createState() => _SkipRippleState();
}

class _SkipRippleState extends State<_SkipRipple> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(milliseconds: 650));
  int _seen = 0;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (widget.seq != _seen && widget.side != 0) {
      _seen = widget.seq;
      reduceMotion(context) ? _c.value = 1 : _c.forward(from: 0);
    }
  }

  @override
  void didUpdateWidget(_SkipRipple old) {
    super.didUpdateWidget(old);
    if (widget.seq != _seen && widget.side != 0) {
      _seen = widget.seq;
      reduceMotion(context) ? _c.value = 1 : _c.forward(from: 0);
    }
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final back = widget.side < 0;
    final active = widget.side != 0;
    return AnimatedOpacity(
      opacity: active ? 1 : 0,
      duration: motion(context, const Duration(milliseconds: 180)),
      child: Align(
        alignment: back ? Alignment.centerLeft : Alignment.centerRight,
        child: FractionallySizedBox(
          widthFactor: 0.38,
          heightFactor: 1,
          child: AnimatedBuilder(
            animation: _c,
            builder: (context, child) => DecoratedBox(
              decoration: BoxDecoration(
                color: Colors.white.withValues(alpha: 0.22 * (1 - Curves.easeIn.transform(_c.value))),
                borderRadius: BorderRadius.horizontal(left: Radius.circular(back ? 0 : 400), right: Radius.circular(back ? 400 : 0)),
              ),
              child: child,
            ),
            child: Center(
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                Icon(back ? Icons.fast_rewind_rounded : Icons.fast_forward_rounded, color: Colors.white, size: 34),
                const Text('10', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: 16)),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}

class _Unavailable extends StatelessWidget {
  const _Unavailable({required this.videoId, required this.text, required this.action});

  final String videoId;
  final String text;
  final String action;

  @override
  Widget build(BuildContext context) => ColoredBox(
        color: Colors.black87,
        child: Center(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            const Icon(Icons.smart_display_outlined, color: Colors.white70, size: 36),
            const SizedBox(height: 8),
            Text(text, style: const TextStyle(color: Colors.white), textAlign: TextAlign.center),
            const SizedBox(height: 8),
            FilledButton(onPressed: () => launchUrl(Uri.https('www.youtube.com', '/watch', {'v': videoId}), mode: LaunchMode.externalApplication), child: Text(action)),
          ]),
        ),
      );
}

class _SubtitleStatus extends ConsumerWidget {
  const _SubtitleStatus({required this.subs, required this.video});

  final AsyncValue<SubtitleSet> subs;
  final VideoSummary video;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final style = t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant);
    return Semantics(
      liveRegion: true,
      child: subs.when(
        loading: () => Row(mainAxisSize: MainAxisSize.min, children: [const SizedBox(width: 14, height: 14, child: CircularProgressIndicator(strokeWidth: 2)), const SizedBox(width: 8), Flexible(child: Text(l.subtitlesLoading, style: style, overflow: TextOverflow.ellipsis))]),
        error: (e, _) => Row(mainAxisSize: MainAxisSize.min, children: [
          Flexible(child: Text('${l.subtitlesFailed} ${errorMessage(l, e)}', style: style?.copyWith(color: t.colorScheme.error), overflow: TextOverflow.ellipsis)),
          TextButton(onPressed: () => ref.read(subtitlesProvider(SubtitlesRequest(video)).notifier).reload(), child: Text(l.retry)),
        ]),
        data: (set) => Row(mainAxisSize: MainAxisSize.min, children: [
          Icon(set.fromCommunity ? Icons.groups_outlined : Icons.person_outline_rounded, size: 14, color: t.colorScheme.onSurfaceVariant),
          const SizedBox(width: 4),
          Flexible(child: Text(set.isEmpty ? l.noSubtitles : (set.fromCommunity ? l.subtitlesFromCommunity : l.ownSubtitles), style: style, overflow: TextOverflow.ellipsis)),
        ]),
      ),
    );
  }
}
