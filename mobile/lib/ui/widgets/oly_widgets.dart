import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../layout/adaptive.dart';
import '../theme/app_theme.dart';
import 'motion.dart';

/// Modal bottom sheet with the app's spring motion, rounded top and a width cap on wide windows.
Future<T?> showOlySheet<T>(BuildContext context, WidgetBuilder builder, {bool scroll = true, double maxWidth = 560}) => showModalBottomSheet<T>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      constraints: BoxConstraints(maxWidth: maxWidth),
      sheetAnimationStyle: sheetMotion(context),
      builder: (c) => SafeArea(top: false, child: scroll ? SingleChildScrollView(child: builder(c)) : builder(c)),
    );

/// Scales down slightly while pressed (springs back on release) and shows the TV focus ring. Wraps any tappable card.
class Pressable extends StatefulWidget {
  const Pressable({super.key, required this.child, required this.onTap, this.radius = OlyTokens.rLg, this.semanticLabel, this.onLongPress});

  final Widget child;
  final VoidCallback? onTap;
  final VoidCallback? onLongPress;
  final double radius;
  final String? semanticLabel;

  @override
  State<Pressable> createState() => _PressableState();
}

class _PressableState extends State<Pressable> {
  bool _down = false;

  void _set(bool v) {
    if (mounted && _down != v) setState(() => _down = v);
  }

  @override
  Widget build(BuildContext context) {
    final r = BorderRadius.circular(widget.radius);
    return Semantics(
      button: true,
      label: widget.semanticLabel,
      excludeSemantics: widget.semanticLabel != null,
      child: FocusRing(
        radius: widget.radius,
        child: AnimatedScale(
          scale: _down ? 0.97 : 1,
          duration: motion(context, const Duration(milliseconds: 160)),
          curve: OlyCurves.spring,
          child: Material(
            type: MaterialType.transparency,
            borderRadius: r,
            child: InkWell(
              borderRadius: r,
              onTap: widget.onTap,
              onLongPress: widget.onLongPress,
              onHighlightChanged: _set,
              child: widget.child,
            ),
          ),
        ),
      ),
    );
  }
}

/// Fades and rises its child into place once; [index] staggers a list (capped so long lists do not wait).
class Reveal extends StatefulWidget {
  const Reveal({super.key, required this.child, this.index = 0});

  final Widget child;
  final int index;

  @override
  State<Reveal> createState() => _RevealState();
}

class _RevealState extends State<Reveal> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(milliseconds: 520));
  Timer? _delay;
  bool _started = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    if (reduceMotion(context)) {
      _c.value = 1;
    } else {
      _delay = Timer(Duration(milliseconds: 45 * widget.index.clamp(0, 8)), () {
        if (mounted) _c.forward();
      });
    }
  }

  @override
  void dispose() {
    _delay?.cancel();
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final a = CurvedAnimation(parent: _c, curve: OlyCurves.ease);
    return FadeTransition(
      opacity: a,
      child: SlideTransition(position: Tween(begin: const Offset(0, 0.06), end: Offset.zero).animate(a), child: widget.child),
    );
  }
}

/// Tidy group of small labels (language badges): one rounded outline with dot separators.
class BadgeGroup extends StatelessWidget {
  const BadgeGroup({super.key, required this.labels, this.color});

  final List<String> labels;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final c = color ?? t.colorScheme.primary;
    return Semantics(
      label: labels.join(', '),
      excludeSemantics: true,
      child: DecoratedBox(
        decoration: BoxDecoration(color: c.withValues(alpha: 0.14), borderRadius: BorderRadius.circular(8)),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
          child: Text(labels.map((e) => e.toUpperCase()).join(' · '), style: t.textTheme.labelSmall?.copyWith(color: c, fontWeight: FontWeight.w700, letterSpacing: 0.4)),
        ),
      ),
    );
  }
}

/// Segmented control with an indicator that slides between options with a small spring. At least 48 dp tall.
class SegmentedPill<T> extends StatelessWidget {
  const SegmentedPill({super.key, required this.options, required this.selected, required this.onChanged, this.compact = false});

  final List<(T, String)> options;
  final T selected;
  final ValueChanged<T> onChanged;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final index = options.indexWhere((o) => o.$1 == selected).clamp(0, options.length - 1);
    return LayoutBuilder(builder: (context, c) {
      final w = (c.maxWidth - 8) / options.length;
      return Container(
        height: compact ? 44 : 52,
        decoration: BoxDecoration(color: t.colorScheme.surfaceContainerHighest, borderRadius: BorderRadius.circular(999)),
        padding: const EdgeInsets.all(4),
        child: Stack(children: [
          AnimatedPositionedDirectional(
            duration: motion(context, const Duration(milliseconds: 380)),
            curve: OlyCurves.spring,
            start: index * w,
            width: w,
            top: 0,
            bottom: 0,
            child: DecoratedBox(decoration: BoxDecoration(gradient: OlyTokens.brand, borderRadius: BorderRadius.circular(999), boxShadow: OlyTokens.glow(OlyColors.darkIndigo))),
          ),
          Row(children: [
            for (final (v, label) in options)
              Expanded(
                child: Semantics(
                  button: true,
                  selected: v == selected,
                  label: label,
                  excludeSemantics: true,
                  child: FocusRing(
                    radius: 999,
                    child: InkWell(
                      borderRadius: BorderRadius.circular(999),
                      onTap: () {
                        if (v != selected) Haptics.select();
                        onChanged(v);
                      },
                      child: Center(
                        child: AnimatedDefaultTextStyle(
                          duration: motion(context, const Duration(milliseconds: 200)),
                          style: TextStyle(fontFamily: appFontFamily, fontSize: compact ? 12.5 : 13.5, fontWeight: v == selected ? FontWeight.w700 : FontWeight.w500, color: v == selected ? Colors.white : t.colorScheme.onSurfaceVariant),
                          // Scales down instead of clipping (long label, large system font); padding keeps it off the pill edge.
                          child: Padding(padding: const EdgeInsets.symmetric(horizontal: 12), child: FittedBox(fit: BoxFit.scaleDown, child: Text(label, maxLines: 1, textAlign: TextAlign.center))),
                        ),
                      ),
                    ),
                  ),
                ),
              ),
          ]),
        ]),
      );
    });
  }
}
