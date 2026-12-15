import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../l10n/app_localizations.dart';
import '../theme/app_theme.dart';
import '../widgets/format.dart';

/// Seek bar drawn by hand: buffered edge, played part in the brand gradient, notches at scene breaks (long gaps between
/// subtitle lines), A and B repeat markers, and a thumb that grows while dragged with a time bubble above it.
/// The video is sought when the finger lifts (or on a tap), never on every drag step, so the player is not flooded.
/// Remote control: focusable, left and right skip 10 s.
class SeekBar extends StatefulWidget {
  const SeekBar({super.key, required this.positionMs, required this.durationMs, required this.bufferedMs, required this.onSeek, required this.onInteract, this.notches = const [], this.markerA, this.markerB, this.focusNode});

  final int positionMs;
  final int durationMs;
  final int bufferedMs;
  final ValueChanged<int> onSeek;
  final VoidCallback onInteract;

  /// Positions (ms) of scene breaks.
  final List<int> notches;
  final int? markerA;
  final int? markerB;
  final FocusNode? focusNode;

  @override
  State<SeekBar> createState() => _SeekBarState();
}

class _SeekBarState extends State<SeekBar> {
  double? _drag; // 0..1 while the finger is down
  bool _focused = false;

  double get _played => widget.durationMs <= 0 ? 0 : (widget.positionMs / widget.durationMs).clamp(0.0, 1.0);

  double _fraction(Offset local, double width) {
    final f = (local.dx / width).clamp(0.0, 1.0);
    return Directionality.of(context) == TextDirection.rtl ? 1 - f : f;
  }

  void _end() {
    final d = _drag;
    if (d == null) return;
    setState(() => _drag = null);
    widget.onSeek((d * widget.durationMs).round());
    HapticFeedback.selectionClick();
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final dur = widget.durationMs;
    final shown = _drag ?? _played;
    final rtl = Directionality.of(context) == TextDirection.rtl;
    return Semantics(
      slider: true,
      label: l.videoPosition,
      value: '${formatClock(l, widget.positionMs)} / ${formatClock(l, dur)}',
      increasedValue: formatClock(l, (widget.positionMs + 10000).clamp(0, dur)),
      decreasedValue: formatClock(l, (widget.positionMs - 10000).clamp(0, dur)),
      onIncrease: dur <= 0 ? null : () => widget.onSeek((widget.positionMs + 10000).clamp(0, dur)),
      onDecrease: dur <= 0 ? null : () => widget.onSeek((widget.positionMs - 10000).clamp(0, dur)),
      child: Focus(
        focusNode: widget.focusNode,
        onFocusChange: (f) => setState(() => _focused = f),
        onKeyEvent: (n, e) {
          if (e is! KeyDownEvent || dur <= 0) return KeyEventResult.ignored;
          final k = e.logicalKey;
          if (k == LogicalKeyboardKey.arrowLeft || k == LogicalKeyboardKey.arrowRight) {
            widget.onInteract();
            final sign = (k == LogicalKeyboardKey.arrowRight ? 1 : -1) * (rtl ? -1 : 1);
            widget.onSeek((widget.positionMs + sign * 10000).clamp(0, dur));
            return KeyEventResult.handled;
          }
          return KeyEventResult.ignored;
        },
        child: LayoutBuilder(builder: (context, c) {
          final w = c.maxWidth;
          return GestureDetector(
            behavior: HitTestBehavior.opaque,
            onTapDown: dur <= 0 ? null : (d) {
              widget.onInteract();
              setState(() => _drag = _fraction(d.localPosition, w));
            },
            onTapUp: (_) => _end(),
            onTapCancel: () => setState(() => _drag = null),
            onHorizontalDragStart: dur <= 0 ? null : (d) {
              widget.onInteract();
              setState(() => _drag = _fraction(d.localPosition, w));
            },
            onHorizontalDragUpdate: dur <= 0 ? null : (d) => setState(() => _drag = _fraction(d.localPosition, w)),
            onHorizontalDragEnd: (_) => _end(),
            onHorizontalDragCancel: () => setState(() => _drag = null),
            child: SizedBox(
              height: 48,
              child: Stack(clipBehavior: Clip.none, children: [
                Positioned.fill(
                  child: RepaintBoundary(
                    child: CustomPaint(
                      painter: _SeekPainter(
                        played: shown,
                        buffered: dur <= 0 ? 0 : (widget.bufferedMs / dur).clamp(0.0, 1.0),
                        notches: dur <= 0 ? const [] : [for (final n in widget.notches) n / dur],
                        a: widget.markerA == null || dur <= 0 ? null : widget.markerA! / dur,
                        b: widget.markerB == null || dur <= 0 ? null : widget.markerB! / dur,
                        dragging: _drag != null,
                        focused: _focused,
                        rtl: rtl,
                        accent: t.colorScheme.secondary,
                      ),
                    ),
                  ),
                ),
                if (_drag != null)
                  Positioned(
                    left: (rtl ? 1 - _drag! : _drag!) * w - 28,
                    top: -30,
                    width: 56,
                    child: IgnorePointer(
                      child: DecoratedBox(
                        decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.8), borderRadius: BorderRadius.circular(8)),
                        child: Padding(padding: const EdgeInsets.symmetric(vertical: 3), child: Text(formatClock(l, (_drag! * dur).round()), textAlign: TextAlign.center, textDirection: TextDirection.ltr, style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w700))),
                      ),
                    ),
                  ),
              ]),
            ),
          );
        }),
      ),
    );
  }
}

class _SeekPainter extends CustomPainter {
  _SeekPainter({required this.played, required this.buffered, required this.notches, required this.a, required this.b, required this.dragging, required this.focused, required this.rtl, required this.accent});

  final double played;
  final double buffered;
  final List<double> notches;
  final double? a;
  final double? b;
  final bool dragging;
  final bool focused;
  final bool rtl;
  final Color accent;

  @override
  void paint(Canvas canvas, Size size) {
    final h = dragging || focused ? 7.0 : 4.0;
    final y = size.height / 2;
    double x(double f) => (rtl ? 1 - f : f) * size.width;
    final track = RRect.fromRectAndRadius(Rect.fromLTWH(0, y - h / 2, size.width, h), Radius.circular(h));
    canvas.drawRRect(track, Paint()..color = Colors.white.withValues(alpha: 0.28));
    void span(double from, double to, Paint p) {
      final l = rtl ? x(to) : x(from);
      final r = rtl ? x(from) : x(to);
      canvas.drawRRect(RRect.fromRectAndRadius(Rect.fromLTRB(l, y - h / 2, r, y + h / 2), Radius.circular(h)), p);
    }
    span(0, buffered, Paint()..color = Colors.white.withValues(alpha: 0.42));
    if (a != null && b != null) span(a!, b!, Paint()..color = accent.withValues(alpha: 0.55));
    final grad = const LinearGradient(colors: [OlyColors.lightIndigo, OlyColors.darkIndigo]).createShader(Rect.fromLTWH(0, 0, size.width, 1));
    span(0, played, Paint()..shader = grad);
    final gap = Paint()..color = const Color(0xFF0E0C24).withValues(alpha: 0.9);
    for (final n in notches) {
      if (n > 0.01 && n < 0.99) canvas.drawRect(Rect.fromCenter(center: Offset(x(n), y), width: 2, height: h), gap);
    }
    for (final m in [a, b]) {
      if (m != null) canvas.drawRRect(RRect.fromRectAndRadius(Rect.fromCenter(center: Offset(x(m), y), width: 4, height: 18), const Radius.circular(2)), Paint()..color = accent);
    }
    final thumbR = dragging ? 11.0 : (focused ? 10.0 : 7.0);
    final c = Offset(x(played), y);
    canvas.drawCircle(c, thumbR + 4, Paint()..color = OlyColors.darkIndigo.withValues(alpha: dragging || focused ? 0.35 : 0));
    canvas.drawCircle(c, thumbR, Paint()..color = Colors.white);
    if (focused) canvas.drawCircle(c, thumbR, Paint()..color = accent..style = PaintingStyle.stroke..strokeWidth = 3);
  }

  @override
  bool shouldRepaint(_SeekPainter o) => o.played != played || o.buffered != buffered || o.dragging != dragging || o.focused != focused || o.a != a || o.b != b || o.rtl != rtl || o.notches != notches;
}
