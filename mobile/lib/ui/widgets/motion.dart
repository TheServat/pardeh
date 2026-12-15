import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

/// True when the user asked the system for less motion (Android "remove animations").
bool reduceMotion(BuildContext context) => MediaQuery.maybeDisableAnimationsOf(context) ?? false;

/// [d] unless motion is reduced, then zero.
Duration motion(BuildContext context, Duration d) => reduceMotion(context) ? Duration.zero : d;

/// App page route: a normal Material transition, or an instant one with reduced motion.
Route<T> appRoute<T>(BuildContext context, WidgetBuilder builder) => reduceMotion(context)
    ? PageRouteBuilder<T>(pageBuilder: (c, _, _) => builder(c), transitionDuration: Duration.zero, reverseTransitionDuration: Duration.zero)
    : MaterialPageRoute<T>(builder: builder);

/// Motion language of the web design system: decelerate for entering, a slight overshoot ("spring") for pills and toggles.
class OlyCurves {
  const OlyCurves._();

  static const Curve ease = Cubic(.2, .7, .2, 1);
  static const Curve spring = Cubic(.34, 1.56, .64, 1);
  static const Curve easeIn = Cubic(.4, 0, 1, 1);
}

/// Sheet animation: a gentle spring on the way up; none with reduced motion.
AnimationStyle sheetMotion(BuildContext context) => reduceMotion(context)
    ? AnimationStyle.noAnimation
    : AnimationStyle(duration: const Duration(milliseconds: 460), reverseDuration: const Duration(milliseconds: 220), curve: OlyCurves.spring, reverseCurve: OlyCurves.easeIn);

/// Haptic feedback on key actions, in one place.
class Haptics {
  const Haptics._();

  static void select() => HapticFeedback.selectionClick();
  static void light() => HapticFeedback.lightImpact();
  static void medium() => HapticFeedback.mediumImpact();
}
