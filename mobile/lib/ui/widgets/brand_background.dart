import 'package:material_ui/material_ui.dart';

import 'motion.dart';

/// A calm, very dim background of subtitle words (English and Persian) drifting slowly, for screens that are not for
/// reading: sign-in, empty states, splash. Static with reduced motion; ignored by screen readers and touches.
class BrandBackground extends StatefulWidget {
  const BrandBackground({super.key, required this.child});

  final Widget child;

  @override
  State<BrandBackground> createState() => _BrandBackgroundState();
}

const List<(String, bool)> _vocabulary = [
  ('hello', false), ('سلام', true), ('story', false), ('داستان', true), ('listen', false), ('گوش کن', true),
  ('and then', false), ('و بعد', true), ('world', false), ('دنیا', true), ('why not?', false), ('چرا که نه؟', true),
  ('subtitles', false), ('زیرنویس', true), ('learn', false), ('یاد بگیر', true), ('dream', false), ('رویا', true),
  ('code', false), ('کد', true), ('science', false), ('علم', true),
];

class _BrandBackgroundState extends State<BrandBackground> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(seconds: 120));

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
    final scheme = Theme.of(context).colorScheme;
    final color = scheme.onSurface.withValues(alpha: 0.075);
    final accent = scheme.secondary.withValues(alpha: 0.12);
    return Stack(fit: StackFit.expand, children: [
      ExcludeSemantics(
        child: IgnorePointer(
          child: RepaintBoundary(child: CustomPaint(painter: _DriftPainter(_c, color, accent, _c.isAnimating))),
        ),
      ),
      widget.child,
    ]);
  }
}

/// One word per horizontal lane, each drifting at its own speed: two words can never overlap, and the lanes keep the
/// field even from top to bottom (no empty half).
class _DriftPainter extends CustomPainter {
  _DriftPainter(this.animation, this.color, this.accent, this.moving) : super(repaint: animation);

  final Animation<double> animation;
  final Color color;
  final Color accent;
  final bool moving;

  @override
  void paint(Canvas canvas, Size size) {
    final t = moving ? animation.value : 0.0;
    const laneH = 58.0;
    final lanes = (size.height / laneH).floor().clamp(3, 16);
    final gap = size.height / lanes;
    for (var i = 0; i < lanes; i++) {
      final (text, rtl) = _vocabulary[(i * 7) % _vocabulary.length];
      final fontSize = 17.0 + (i * 5) % 13;
      final tp = TextPainter(
        text: TextSpan(text: text, style: TextStyle(fontFamily: 'Vazirmatn', fontSize: fontSize, color: i % 4 == 1 ? accent : color)),
        textDirection: rtl ? TextDirection.rtl : TextDirection.ltr,
      )..layout();
      final dir = i.isEven ? 1.0 : -1.0;
      final speed = 1 + (i * 37 % 10) / 10;
      final phase = (i * 0.381966) % 1;
      final x = (((phase + dir * speed * t * 2) % 1) + 1) % 1 * (size.width + tp.width) - tp.width;
      tp.paint(canvas, Offset(x, gap * i + (gap - tp.height) / 2));
    }
  }

  @override
  bool shouldRepaint(_DriftPainter old) => old.color != color || old.accent != accent || old.moving != moving;
}
