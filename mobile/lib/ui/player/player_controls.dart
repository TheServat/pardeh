import 'package:material_ui/material_ui.dart';

import '../l10n/app_localizations.dart';
import '../layout/adaptive.dart';
import '../theme/app_theme.dart';
import '../widgets/format.dart';
import '../widgets/motion.dart';
import 'player_port.dart';
import 'seek_bar.dart';

/// Round, translucent icon button used on the video: 48 dp target, visible focus ring, springy press.
class VideoButton extends StatefulWidget {
  const VideoButton({super.key, required this.icon, required this.tooltip, required this.onPressed, this.size = 48, this.iconSize = 24, this.active = false, this.focusNode, this.filled = true});

  final IconData icon;
  final String tooltip;
  final VoidCallback onPressed;
  final double size;
  final double iconSize;
  final bool active;
  final bool filled;
  final FocusNode? focusNode;

  @override
  State<VideoButton> createState() => _VideoButtonState();
}

class _VideoButtonState extends State<VideoButton> {
  bool _down = false;

  @override
  Widget build(BuildContext context) {
    final accent = Theme.of(context).colorScheme.secondary;
    return Semantics(
      button: true,
      label: widget.tooltip,
      toggled: widget.active ? true : null,
      excludeSemantics: true,
      child: Tooltip(
        message: widget.tooltip,
        child: FocusRing(
          radius: widget.size,
          child: AnimatedScale(
            scale: _down ? 0.88 : 1,
            duration: motion(context, const Duration(milliseconds: 150)),
            curve: OlyCurves.spring,
            child: Material(
              color: widget.active ? accent.withValues(alpha: 0.9) : (widget.filled ? Colors.black.withValues(alpha: 0.38) : Colors.transparent),
              shape: const CircleBorder(),
              child: InkResponse(
                focusNode: widget.focusNode,
                customBorder: const CircleBorder(),
                containedInkWell: true,
                highlightShape: BoxShape.circle,
                onHighlightChanged: (v) => setState(() => _down = v),
                onTap: widget.onPressed,
                child: SizedBox(width: widget.size, height: widget.size, child: Icon(widget.icon, size: widget.iconSize, color: widget.active ? OlyColors.onCta : Colors.white)),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Chrome over the video: top bar (back, title, line loop, subtitles, more), a centre cluster (previous line, 10 s back,
/// play or pause, 10 s forward, next line) and the bottom seek bar. It fades as one unit; hidden controls take no
/// touches and no focus. Locked: everything is replaced by one unlock button.
class PlayerControls extends StatelessWidget {
  const PlayerControls({
    super.key,
    required this.visible,
    required this.snapshot,
    required this.landscape,
    required this.looping,
    required this.title,
    required this.onTogglePlay,
    required this.onSeekRelative,
    required this.onSeek,
    required this.onFullscreen,
    required this.onSubtitles,
    required this.onTools,
    required this.onLoop,
    required this.onPrevLine,
    required this.onNextLine,
    required this.onInteract,
    this.onBack,
    this.onSpeed,
    this.locked = false,
    this.onUnlock,
    this.notches = const [],
    this.markerA,
    this.markerB,
    this.playFocus,
    this.seekFocus,
  });

  final bool visible;
  final PlayerSnapshot snapshot;
  final bool landscape;
  final bool looping;
  final String title;
  final bool locked;
  final VoidCallback onTogglePlay;
  final ValueChanged<int> onSeekRelative;
  final ValueChanged<int> onSeek;
  final VoidCallback onFullscreen;
  final VoidCallback onSubtitles;
  final VoidCallback onTools;
  final VoidCallback onLoop;
  final VoidCallback onPrevLine;
  final VoidCallback onNextLine;
  final VoidCallback? onBack;
  final VoidCallback? onSpeed;
  final VoidCallback? onUnlock;
  final List<int> notches;
  final int? markerA;
  final int? markerB;

  /// Called for any touch on the controls so the auto-hide timer restarts.
  final VoidCallback onInteract;
  final FocusNode? playFocus;
  final FocusNode? seekFocus;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final dur = snapshot.durationMs;
    void act(VoidCallback f) {
      onInteract();
      f();
    }

    return AnimatedOpacity(
      opacity: visible ? 1 : 0,
      duration: motion(context, const Duration(milliseconds: 220)),
      curve: OlyCurves.ease,
      child: IgnorePointer(
        ignoring: !visible,
        child: locked
            ? Align(alignment: AlignmentDirectional.centerStart, child: Padding(padding: const EdgeInsets.all(16), child: VideoButton(icon: Icons.lock_open_rounded, tooltip: l.unlockControls, onPressed: () => onUnlock?.call(), size: 56, iconSize: 28, active: true)))
            : LayoutBuilder(builder: (context, c) {
                final compact = c.maxHeight < 300;
                final big = c.maxHeight > 520; // TV and large tablets
                final playSize = compact ? 60.0 : (big ? 96.0 : 72.0);
                return Stack(children: [
                  const Positioned.fill(
                    child: IgnorePointer(
                      child: DecoratedBox(
                        decoration: BoxDecoration(gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Color(0xB3080618), Color(0x00080618), Color(0x00080618), Color(0xCC080618)], stops: [0, 0.32, 0.55, 1])),
                      ),
                    ),
                  ),
                  // Top bar
                  PositionedDirectional(
                    top: 0,
                    start: 4,
                    end: 4,
                    child: Row(children: [
                      if (onBack != null) VideoButton(icon: Directionality.of(context) == TextDirection.rtl ? Icons.arrow_forward_rounded : Icons.arrow_back_rounded, tooltip: l.back, onPressed: () => act(onBack!), filled: false),
                      Expanded(child: Padding(padding: const EdgeInsets.symmetric(horizontal: 8), child: Text(title, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 15, shadows: [Shadow(blurRadius: 6)])))),
                      if (snapshot.speed != 1.0 && onSpeed != null) _SpeedChip(speed: snapshot.speed, onTap: () => act(onSpeed!)),
                      VideoButton(icon: Icons.repeat_one_rounded, tooltip: l.loopLine, active: looping, onPressed: () => act(onLoop), filled: false),
                      VideoButton(icon: Icons.closed_caption_rounded, tooltip: l.subtitleSettings, onPressed: () => act(onSubtitles), filled: false),
                      VideoButton(icon: Icons.more_vert_rounded, tooltip: l.playerTools, onPressed: () => act(onTools), filled: false),
                    ]),
                  ),
                  // Centre cluster
                  Center(
                    child: Row(mainAxisSize: MainAxisSize.min, children: [
                      VideoButton(icon: Icons.skip_previous_rounded, tooltip: l.previousLine, size: 44, iconSize: 26, onPressed: () => act(onPrevLine)),
                      SizedBox(width: compact ? 6 : 14),
                      VideoButton(icon: Icons.replay_10_rounded, tooltip: l.seekBack10, size: compact ? 48 : 56, iconSize: compact ? 28 : 32, onPressed: () => act(() => onSeekRelative(-10000))),
                      SizedBox(width: compact ? 10 : 20),
                      _PlayButton(size: playSize, snapshot: snapshot, focusNode: playFocus, onPressed: () => act(onTogglePlay), label: snapshot.playing ? l.pause : l.play),
                      SizedBox(width: compact ? 10 : 20),
                      VideoButton(icon: Icons.forward_10_rounded, tooltip: l.seekForward10, size: compact ? 48 : 56, iconSize: compact ? 28 : 32, onPressed: () => act(() => onSeekRelative(10000))),
                      SizedBox(width: compact ? 6 : 14),
                      VideoButton(icon: Icons.skip_next_rounded, tooltip: l.nextLine, size: 44, iconSize: 26, onPressed: () => act(onNextLine)),
                    ]),
                  ),
                  // Bottom: seek bar and times
                  PositionedDirectional(
                    start: 12,
                    end: 4,
                    bottom: 0,
                    child: Row(children: [
                      _Time(formatClock(l, snapshot.positionMs)),
                      const SizedBox(width: 6),
                      Expanded(child: SeekBar(positionMs: snapshot.positionMs, durationMs: dur, bufferedMs: snapshot.bufferedMs, notches: notches, markerA: markerA, markerB: markerB, focusNode: seekFocus, onSeek: onSeek, onInteract: onInteract)),
                      const SizedBox(width: 6),
                      _Time(formatClock(l, dur)),
                      VideoButton(icon: landscape ? Icons.fullscreen_exit_rounded : Icons.fullscreen_rounded, tooltip: landscape ? l.exitFullscreen : l.fullscreen, onPressed: () => act(onFullscreen), filled: false),
                    ]),
                  ),
                ]);
              }),
      ),
    );
  }
}

class _Time extends StatelessWidget {
  const _Time(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Text(text, textDirection: TextDirection.ltr, style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w600, fontFeatures: [FontFeature.tabularFigures()], shadows: [Shadow(blurRadius: 4)]));
}

class _SpeedChip extends StatelessWidget {
  const _SpeedChip({required this.speed, required this.onTap});

  final double speed;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Semantics(
        button: true,
        label: '${speed}x',
        excludeSemantics: true,
        child: FocusRing(
          radius: 20,
          child: InkWell(
            borderRadius: BorderRadius.circular(20),
            onTap: onTap,
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 48, minWidth: 48),
              child: Center(
                child: DecoratedBox(
                  decoration: BoxDecoration(color: Theme.of(context).colorScheme.secondary, borderRadius: BorderRadius.circular(12)),
                  child: Padding(padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3), child: Text(localizeDigits('${_fmt(speed)}×', L10n.of(context).localeName), style: const TextStyle(color: OlyColors.onCta, fontWeight: FontWeight.w800, fontSize: 12.5))),
                ),
              ),
            ),
          ),
        ),
      );
}

String _fmt(double v) => v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toString();

/// Big play button: brand gradient disc with a glow ring that breathes while paused; the icon morphs play/pause.
class _PlayButton extends StatefulWidget {
  const _PlayButton({required this.size, required this.snapshot, required this.onPressed, required this.label, this.focusNode});

  final double size;
  final PlayerSnapshot snapshot;
  final VoidCallback onPressed;
  final String label;
  final FocusNode? focusNode;

  @override
  State<_PlayButton> createState() => _PlayButtonState();
}

class _PlayButtonState extends State<_PlayButton> with TickerProviderStateMixin {
  late final AnimationController _icon = AnimationController(vsync: this, duration: const Duration(milliseconds: 260), value: widget.snapshot.playing ? 1 : 0);
  late final AnimationController _pulse = AnimationController(vsync: this, duration: const Duration(milliseconds: 1800));
  bool _down = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _syncPulse();
  }

  void _syncPulse() {
    if (!widget.snapshot.playing && !reduceMotion(context)) {
      if (!_pulse.isAnimating) _pulse.repeat();
    } else {
      _pulse.stop();
      _pulse.value = 0;
    }
  }

  @override
  void didUpdateWidget(_PlayButton old) {
    super.didUpdateWidget(old);
    if (old.snapshot.playing != widget.snapshot.playing) {
      widget.snapshot.playing ? _icon.forward() : _icon.reverse();
      _syncPulse();
    }
  }

  @override
  void dispose() {
    _icon.dispose();
    _pulse.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final s = widget.size;
    final loading = !widget.snapshot.ready && !widget.snapshot.failed;
    final ended = widget.snapshot.ended;
    return Semantics(
      button: true,
      label: widget.label,
      excludeSemantics: true,
      child: FocusRing(
        radius: s,
        child: SizedBox(
          width: s,
          height: s,
          child: Stack(alignment: Alignment.center, clipBehavior: Clip.none, children: [
            AnimatedBuilder(
              animation: _pulse,
              builder: (context, _) => Container(
                width: s * (1 + 0.35 * _pulse.value),
                height: s * (1 + 0.35 * _pulse.value),
                decoration: BoxDecoration(shape: BoxShape.circle, color: OlyColors.darkIndigo.withValues(alpha: 0.35 * (1 - _pulse.value))),
              ),
            ),
            AnimatedScale(
              scale: _down ? 0.9 : 1,
              duration: motion(context, const Duration(milliseconds: 160)),
              curve: OlyCurves.spring,
              child: Material(
                shape: const CircleBorder(),
                clipBehavior: Clip.antiAlias,
                elevation: 6,
                shadowColor: OlyColors.darkIndigo,
                child: Ink(
                  decoration: const BoxDecoration(shape: BoxShape.circle, gradient: OlyTokens.brand),
                  child: InkResponse(
                    focusNode: widget.focusNode,
                    containedInkWell: true,
                    highlightShape: BoxShape.circle,
                    onHighlightChanged: (v) => setState(() => _down = v),
                    onTap: widget.onPressed,
                    child: SizedBox(
                      width: s,
                      height: s,
                      child: loading
                          ? Padding(padding: EdgeInsets.all(s * 0.28), child: const CircularProgressIndicator(strokeWidth: 3, color: Colors.white))
                          : ended
                              ? Icon(Icons.replay_rounded, color: Colors.white, size: s * 0.55)
                              : Center(child: AnimatedIcon(icon: AnimatedIcons.play_pause, progress: _icon, color: Colors.white, size: s * 0.55)),
                    ),
                  ),
                ),
              ),
            ),
          ]),
        ),
      ),
    );
  }
}
