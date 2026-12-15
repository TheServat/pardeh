import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

/// Width classes (Material window size classes). Android TV always uses the expanded layouts plus 10-foot sizing.
enum WindowClass { compact, medium, expanded }

const double mediumBreakpoint = 600;
const double expandedBreakpoint = 840;

WindowClass windowClassOf(double width) => width < mediumBreakpoint ? WindowClass.compact : (width < expandedBreakpoint ? WindowClass.medium : WindowClass.expanded);

/// True on Android TV (10-foot UI, remote control). Set once at startup from the platform; overridable in tests and
/// with `--dart-define=OLY_TV=true` for development on a phone or emulator.
final isTvProvider = Provider<bool>((ref) => const bool.fromEnvironment('OLY_TV'));

Future<bool> detectTv() async {
  if (const bool.fromEnvironment('OLY_TV')) return true;
  try {
    return await const MethodChannel('oly/device').invokeMethod<bool>('isTv') ?? false;
  } on Object {
    return false; // not Android, or the channel is missing
  }
}

/// Fraction of each screen edge kept free on TV, because many televisions crop the picture (overscan).
const double tvOverscan = 0.05;

/// On TV: overscan-safe padding (through MediaQuery, so SafeArea honours it) and larger text.
class TvScope extends StatelessWidget {
  const TvScope({super.key, required this.enabled, required this.child});

  final bool enabled;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    if (!enabled) return child;
    final mq = MediaQuery.of(context);
    final inset = EdgeInsets.symmetric(horizontal: mq.size.width * tvOverscan, vertical: mq.size.height * tvOverscan);
    return MediaQuery(
      data: mq.copyWith(
        padding: mq.padding + inset,
        viewPadding: mq.viewPadding + inset,
        textScaler: TextScaler.linear(mq.textScaler.scale(1) * 1.25),
      ),
      child: child,
    );
  }
}

/// A visible focus ring for remote control navigation, around [child] while it (or a descendant) has focus.
class FocusRing extends StatefulWidget {
  const FocusRing({super.key, required this.child, this.radius = 16});

  final Widget child;
  final double radius;

  @override
  State<FocusRing> createState() => _FocusRingState();
}

class _FocusRingState extends State<FocusRing> {
  bool _focused = false;

  @override
  Widget build(BuildContext context) => Focus(
        canRequestFocus: false,
        skipTraversal: true,
        onFocusChange: (f) => setState(() => _focused = f),
        child: DecoratedBox(
          position: DecorationPosition.foreground,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(widget.radius),
            border: Border.all(color: _focused ? Theme.of(context).colorScheme.secondary : Colors.transparent, width: 3),
          ),
          child: widget.child,
        ),
      );
}
