import 'dart:async';
import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../theme/app_theme.dart';
import 'motion.dart';

/// A small stylised video player with two subtitle lines that change every few seconds. Used on sign-in, in the
/// onboarding and the guide, so the app shows what it does instead of describing it. Static with reduced motion.
class MockPlayer extends StatefulWidget {
  const MockPlayer({super.key, this.lines = _defaultLines, this.showControls = true, this.accent = false});

  final List<(String, String)> lines;
  final bool showControls;
  final bool accent;

  static const List<(String, String)> _defaultLines = [
    ('Every morning the forest wakes up.', 'هر صبح جنگل بیدار می‌شود.'),
    ('A big rabbit steps out to feel the sun.', 'یک خرگوش بزرگ بیرون می‌آید.'),
    ('Learning is better with two languages.', 'یادگیری با دو زبان بهتر است.'),
  ];

  @override
  State<MockPlayer> createState() => _MockPlayerState();
}

class _MockPlayerState extends State<MockPlayer> {
  int _i = 0;
  Timer? _timer;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _timer?.cancel();
    if (!reduceMotion(context)) {
      _timer = Timer.periodic(const Duration(milliseconds: 2800), (_) {
        if (mounted) setState(() => _i = (_i + 1) % widget.lines.length);
      });
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final (en, fa) = widget.lines[_i];
    return ExcludeSemantics(
      child: AspectRatio(
        aspectRatio: 16 / 9,
        child: LayoutBuilder(builder: (context, c) {
          final u = c.maxWidth / 320; // everything scales from a 320 px design
          return ClipRRect(
            borderRadius: BorderRadius.circular(OlyTokens.rXl * u.clamp(0.6, 1.4)),
            child: Stack(fit: StackFit.expand, children: [
              const RepaintBoundary(child: CustomPaint(painter: _ScenePainter())),
              if (widget.showControls) ...[
                Center(child: Container(width: 52 * u, height: 52 * u, decoration: const BoxDecoration(shape: BoxShape.circle, gradient: OlyTokens.brand), child: Icon(Icons.play_arrow_rounded, color: Colors.white, size: 32 * u))),
                Positioned(left: 14 * u, right: 14 * u, bottom: 10 * u, child: ClipRRect(borderRadius: BorderRadius.circular(4), child: LinearProgressIndicator(value: 0.38, minHeight: 4 * u.clamp(0.7, 1.5), backgroundColor: Colors.white24, color: OlyColors.cta))),
              ],
              Align(
                alignment: Alignment.bottomCenter,
                child: Padding(
                  padding: EdgeInsets.only(bottom: 26 * u),
                  child: AnimatedSwitcher(
                    duration: motion(context, const Duration(milliseconds: 320)),
                    switchInCurve: OlyCurves.ease,
                    transitionBuilder: (w, a) => FadeTransition(opacity: a, child: SlideTransition(position: Tween(begin: const Offset(0, 0.25), end: Offset.zero).animate(a), child: w)),
                    child: DecoratedBox(
                      key: ValueKey(_i),
                      decoration: BoxDecoration(color: const Color(0xC7080618), borderRadius: BorderRadius.circular(8 * u)),
                      child: Padding(
                        padding: EdgeInsets.symmetric(horizontal: 10 * u, vertical: 4 * u),
                        child: Column(mainAxisSize: MainAxisSize.min, children: [
                          Text(en, textDirection: TextDirection.ltr, style: TextStyle(color: Colors.white, fontSize: 11 * u, fontWeight: FontWeight.w500, height: 1.3)),
                          Text(fa, textDirection: TextDirection.rtl, style: TextStyle(color: const Color(0xFFFFE3C2), fontSize: 11.5 * u, height: 1.4)),
                        ]),
                      ),
                    ),
                  ),
                ),
              ),
            ]),
          );
        }),
      ),
    );
  }
}

class _ScenePainter extends CustomPainter {
  const _ScenePainter();

  @override
  void paint(Canvas canvas, Size s) {
    final sky = const LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Color(0xFF2B2670), Color(0xFF6B4A8F), Color(0xFFF59A4E)]).createShader(Offset.zero & s);
    canvas.drawRect(Offset.zero & s, Paint()..shader = sky);
    canvas.drawCircle(Offset(s.width * 0.72, s.height * 0.5), s.height * 0.16, Paint()..color = const Color(0xFFFFD9A8));
    Path hill(double base, double amp, double phase) {
      final p = Path()..moveTo(0, s.height);
      for (double x = 0; x <= s.width; x += 4) {
        p.lineTo(x, s.height * base - amp * s.height * math.sin(x / s.width * math.pi * 1.6 + phase));
      }
      return p..lineTo(s.width, s.height)..close();
    }
    canvas.drawPath(hill(0.72, 0.07, 0.4), Paint()..color = const Color(0xFF1C1850));
    canvas.drawPath(hill(0.84, 0.05, 2.0), Paint()..color = const Color(0xFF0E0C24));
  }

  @override
  bool shouldRepaint(_ScenePainter old) => false;
}

enum StateKind { emptyLibrary, offline, error, noResults, community, learn }

/// Empty, offline and error pictures: a soft indigo disc with a simple brand-coloured drawing, a little float motion.
class StateIllustration extends StatefulWidget {
  const StateIllustration({super.key, required this.kind, this.size = 160});

  final StateKind kind;
  final double size;

  @override
  State<StateIllustration> createState() => _StateIllustrationState();
}

class _StateIllustrationState extends State<StateIllustration> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(seconds: 4));

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (reduceMotion(context)) {
      _c.stop();
    } else if (!_c.isAnimating) {
      _c.repeat();
    }
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return ExcludeSemantics(
      child: SizedBox(
        width: widget.size,
        height: widget.size,
        child: RepaintBoundary(child: CustomPaint(painter: _StatePainter(widget.kind, _c, t.colorScheme.primary, t.colorScheme.secondary, t.colorScheme.surfaceContainerHighest))),
      ),
    );
  }
}

class _StatePainter extends CustomPainter {
  _StatePainter(this.kind, this.t, this.indigo, this.amber, this.surface) : super(repaint: t);

  final StateKind kind;
  final Animation<double> t;
  final Color indigo;
  final Color amber;
  final Color surface;

  @override
  void paint(Canvas canvas, Size s) {
    final c = s.center(Offset.zero);
    final r = s.width / 2;
    final bob = math.sin(t.value * math.pi * 2) * s.height * 0.025;
    canvas.drawCircle(c, r * 0.92, Paint()..shader = RadialGradient(colors: [indigo.withValues(alpha: 0.28), indigo.withValues(alpha: 0.04)]).createShader(Rect.fromCircle(center: c, radius: r)));
    canvas.save();
    canvas.translate(0, bob);
    final fill = Paint()..color = surface;
    final stroke = Paint()..color = indigo..style = PaintingStyle.stroke..strokeWidth = s.width * 0.025..strokeCap = StrokeCap.round..strokeJoin = StrokeJoin.round;
    final solid = Paint()..color = amber;
    switch (kind) {
      case StateKind.emptyLibrary:
        // Three stacked video cards, the front one with a play triangle and subtitle lines.
        for (var i = 2; i >= 0; i--) {
          final rect = RRect.fromRectAndRadius(Rect.fromCenter(center: c + Offset(0, -i * r * 0.14 - r * 0.02), width: r * (1.1 - i * 0.14), height: r * 0.7), Radius.circular(r * 0.1));
          canvas.drawRRect(rect, i == 0 ? fill : (Paint()..color = surface.withValues(alpha: 0.6)));
          canvas.drawRRect(rect, stroke..color = indigo.withValues(alpha: i == 0 ? 1 : 0.5));
        }
        final p = Path()..moveTo(c.dx - r * 0.1, c.dy - r * 0.3)..lineTo(c.dx + r * 0.14, c.dy - r * 0.16)..lineTo(c.dx - r * 0.1, c.dy - r * 0.02)..close();
        canvas.drawPath(p, solid);
        for (final (w, y) in [(0.6, 0.12), (0.4, 0.22)]) {
          canvas.drawRRect(RRect.fromRectAndRadius(Rect.fromCenter(center: c + Offset(0, r * y), width: r * w, height: r * 0.06), Radius.circular(r * 0.03)), Paint()..color = indigo.withValues(alpha: 0.7));
        }
      case StateKind.offline:
        final cloud = Path()
          ..addOval(Rect.fromCenter(center: c + Offset(-r * 0.18, r * 0.05), width: r * 0.5, height: r * 0.5))
          ..addOval(Rect.fromCenter(center: c + Offset(r * 0.1, -r * 0.08), width: r * 0.62, height: r * 0.62))
          ..addOval(Rect.fromCenter(center: c + Offset(r * 0.3, r * 0.12), width: r * 0.44, height: r * 0.44))
          ..addRRect(RRect.fromRectAndRadius(Rect.fromCenter(center: c + Offset(r * 0.05, r * 0.2), width: r * 0.9, height: r * 0.3), Radius.circular(r * 0.15)));
        canvas.drawPath(cloud, fill);
        canvas.drawLine(c + Offset(-r * 0.45, -r * 0.4), c + Offset(r * 0.5, r * 0.5), stroke..color = amber..strokeWidth = s.width * 0.04);
      case StateKind.error:
        final tri = Path()..moveTo(c.dx, c.dy - r * 0.45)..lineTo(c.dx + r * 0.5, c.dy + r * 0.4)..lineTo(c.dx - r * 0.5, c.dy + r * 0.4)..close();
        canvas.drawPath(tri, fill);
        canvas.drawPath(tri, stroke..color = amber..strokeWidth = s.width * 0.03);
        canvas.drawLine(c + Offset(0, -r * 0.15), c + Offset(0, r * 0.1), stroke..color = amber..strokeWidth = s.width * 0.04);
        canvas.drawCircle(c + Offset(0, r * 0.25), s.width * 0.02, solid);
      case StateKind.noResults:
        canvas.drawCircle(c + Offset(-r * 0.06, -r * 0.06), r * 0.36, fill);
        canvas.drawCircle(c + Offset(-r * 0.06, -r * 0.06), r * 0.36, stroke..color = indigo);
        canvas.drawLine(c + Offset(r * 0.2, r * 0.2), c + Offset(r * 0.5, r * 0.5), stroke..color = amber..strokeWidth = s.width * 0.05);
        canvas.drawLine(c + Offset(-r * 0.22, -r * 0.06), c + Offset(r * 0.1, -r * 0.06), stroke..color = indigo.withValues(alpha: 0.6)..strokeWidth = s.width * 0.02);
      case StateKind.community:
        for (final (dx, dy, k) in [(-0.38, 0.08, 0.7), (0.38, 0.08, 0.7), (0.0, -0.05, 1.0)]) {
          final o = c + Offset(r * dx, r * dy);
          canvas.drawCircle(o + Offset(0, -r * 0.14 * k), r * 0.15 * k, k == 1.0 ? solid : (Paint()..color = indigo.withValues(alpha: 0.7)));
          final body = RRect.fromRectAndRadius(Rect.fromCenter(center: o + Offset(0, r * 0.2 * k), width: r * 0.46 * k, height: r * 0.28 * k), Radius.circular(r * 0.14 * k));
          canvas.drawRRect(body, k == 1.0 ? solid : (Paint()..color = indigo.withValues(alpha: 0.7)));
        }
      case StateKind.learn:
        // A path of three steps climbing to a flag.
        final pts = [c + Offset(-r * 0.5, r * 0.4), c + Offset(-r * 0.1, r * 0.1), c + Offset(r * 0.2, -r * 0.1), c + Offset(r * 0.45, -r * 0.4)];
        final path = Path()..moveTo(pts[0].dx, pts[0].dy);
        for (final p in pts.skip(1)) {
          path.lineTo(p.dx, p.dy);
        }
        canvas.drawPath(path, stroke..color = indigo.withValues(alpha: 0.6)..strokeWidth = s.width * 0.02);
        for (final p in pts.take(3)) {
          canvas.drawCircle(p, r * 0.09, fill);
          canvas.drawCircle(p, r * 0.09, stroke..color = indigo..strokeWidth = s.width * 0.025);
        }
        canvas.drawLine(pts[3], pts[3] + Offset(0, -r * 0.3), stroke..color = indigo..strokeWidth = s.width * 0.02);
        canvas.drawPath(Path()..moveTo(pts[3].dx, pts[3].dy - r * 0.3)..lineTo(pts[3].dx + r * 0.25, pts[3].dy - r * 0.22)..lineTo(pts[3].dx, pts[3].dy - r * 0.14)..close(), solid);
    }
    canvas.restore();
  }

  @override
  bool shouldRepaint(_StatePainter old) => old.kind != kind || old.indigo != indigo || old.amber != amber;
}

/// A window frame (desktop app) or phone frame around [child], for the "make on desktop, watch on phone" pictures.
class DeviceFrame extends StatelessWidget {
  const DeviceFrame({super.key, required this.child, this.phone = false, this.label});

  final Widget child;
  final bool phone;
  final String? label;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return ExcludeSemantics(
      child: DecoratedBox(
        decoration: BoxDecoration(color: t.colorScheme.surface, borderRadius: BorderRadius.circular(phone ? 22 : 14), border: Border.all(color: t.colorScheme.outline, width: phone ? 3 : 1.5), boxShadow: OlyTokens.glow(t.colorScheme.primary, a: 0.35)),
        child: Padding(
          padding: EdgeInsets.fromLTRB(8, phone ? 14 : 4, 8, 8),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            if (!phone)
              Padding(
                padding: const EdgeInsets.only(bottom: 6, top: 2),
                child: Row(children: [for (final c in [Color(0xFFFF8A7A), Color(0xFFF5C14E), Color(0xFF6FD69A)]) Container(width: 7, height: 7, margin: const EdgeInsetsDirectional.only(end: 4), decoration: BoxDecoration(color: c, shape: BoxShape.circle)), if (label != null) Expanded(child: Text(label!, textAlign: TextAlign.center, style: t.textTheme.labelSmall))]),
              ),
            child,
          ]),
        ),
      ),
    );
  }
}
