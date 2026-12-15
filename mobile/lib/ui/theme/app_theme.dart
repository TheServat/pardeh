import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

/// Brand tokens, mirrored from `frontend/src/styles/tokens.css` (deep indigo night, light paper, amber call to action).
/// Contrast follows the tokens file (WCAG 2.2 AA for text on its surface).
class OlyColors {
  const OlyColors._();

  static const darkBg = Color(0xFF0E0C24);
  static const darkSurface = Color(0xFF171437);
  static const darkSurface2 = Color(0xFF211D4A);
  static const darkLine = Color(0xFF34306B);
  static const darkText = Color(0xFFF6F5FF);
  static const darkMuted = Color(0xFFACA7D6);
  static const darkIndigo = Color(0xFF8D85F7);
  static const darkDanger = Color(0xFFFF8A7A);

  static const lightBg = Color(0xFFF4F3FA);
  static const lightSurface = Color(0xFFFFFFFF);
  static const lightSurface2 = Color(0xFFECEBF8);
  static const lightLine = Color(0xFFD6D3EA);
  static const lightText = Color(0xFF15122E);
  static const lightMuted = Color(0xFF5A5675);
  static const lightIndigo = Color(0xFF4F46D8);
  static const lightDanger = Color(0xFFC4301F);

  static const cta = Color(0xFFF59A4E);
  static const onCta = Color(0xFF1B1206);
}

const String appFontFamily = 'Vazirmatn';

/// Shape, gradient and elevation tokens shared by every screen (radius sm 8 / md 12 / lg 16 / xl 22, as the web design system).
class OlyTokens {
  const OlyTokens._();

  static const double rSm = 8, rMd = 12, rLg = 16, rXl = 22;

  static const LinearGradient brand = LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xFF5B52E6), Color(0xFF8D85F7)]);
  static const LinearGradient cta = LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xFFFFB978), OlyColors.cta]);
  static const LinearGradient night = LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Color(0xFF1C1850), OlyColors.darkBg]);

  /// Soft glow under raised dark surfaces (brand indigo, never pure black, so cards look lit from within).
  static List<BoxShadow> glow(Color c, {double a = 0.28}) => [BoxShadow(color: c.withValues(alpha: a), blurRadius: 24, offset: const Offset(0, 10), spreadRadius: -8)];
}

ThemeData buildTheme(Brightness b) {
  final dark = b == Brightness.dark;
  final scheme = ColorScheme(
    brightness: b,
    primary: dark ? OlyColors.darkIndigo : OlyColors.lightIndigo,
    onPrimary: dark ? OlyColors.darkBg : Colors.white,
    secondary: OlyColors.cta,
    onSecondary: OlyColors.onCta,
    error: dark ? OlyColors.darkDanger : OlyColors.lightDanger,
    onError: dark ? OlyColors.darkBg : Colors.white,
    surface: dark ? OlyColors.darkSurface : OlyColors.lightSurface,
    onSurface: dark ? OlyColors.darkText : OlyColors.lightText,
    onSurfaceVariant: dark ? OlyColors.darkMuted : OlyColors.lightMuted,
    surfaceContainerHighest: dark ? OlyColors.darkSurface2 : OlyColors.lightSurface2,
    outline: dark ? OlyColors.darkLine : OlyColors.lightLine,
    outlineVariant: dark ? OlyColors.darkLine : OlyColors.lightLine,
  );
  const minTap = Size(48, 48); // Material accessibility minimum for touch targets
  return ThemeData(
    useMaterial3: true,
    brightness: b,
    colorScheme: scheme,
    fontFamily: appFontFamily,
    // Remote control: a strong, visible focus highlight on every Material control.
    focusColor: scheme.secondary.withValues(alpha: 0.38),
    scaffoldBackgroundColor: dark ? OlyColors.darkBg : OlyColors.lightBg,
    appBarTheme: AppBarTheme(
      backgroundColor: dark ? OlyColors.darkBg : OlyColors.lightBg,
      foregroundColor: scheme.onSurface,
      elevation: 0,
      scrolledUnderElevation: 0,
      systemOverlayStyle: dark ? SystemUiOverlayStyle.light : SystemUiOverlayStyle.dark,
    ),
    splashFactory: InkSparkle.splashFactory,
    bottomSheetTheme: BottomSheetThemeData(
      backgroundColor: dark ? OlyColors.darkSurface : OlyColors.lightSurface,
      modalBarrierColor: const Color(0x9E080618),
      showDragHandle: true,
      dragHandleColor: scheme.onSurfaceVariant.withValues(alpha: 0.5),
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(OlyTokens.rXl))),
      clipBehavior: Clip.antiAlias,
    ),
    chipTheme: ChipThemeData(
      shape: const StadiumBorder(),
      side: BorderSide(color: scheme.outline),
      backgroundColor: Colors.transparent,
      selectedColor: scheme.primary.withValues(alpha: 0.2),
      checkmarkColor: scheme.primary,
      labelStyle: TextStyle(fontFamily: appFontFamily, color: scheme.onSurface, fontSize: 13.5),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: scheme.surfaceContainerHighest,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(OlyTokens.rMd), borderSide: BorderSide.none),
      focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(OlyTokens.rMd), borderSide: BorderSide(color: scheme.primary, width: 2)),
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
    ),
    dialogTheme: DialogThemeData(backgroundColor: scheme.surface, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(OlyTokens.rXl))),
    sliderTheme: SliderThemeData(trackHeight: 4, thumbShape: const RoundSliderThumbShape(enabledThumbRadius: 8), overlayShape: const RoundSliderOverlayShape(overlayRadius: 20), activeTrackColor: scheme.primary, inactiveTrackColor: scheme.outline),
    cardTheme: CardThemeData(
      color: scheme.surface,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(OlyTokens.rLg), side: BorderSide(color: scheme.outline)),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(backgroundColor: scheme.secondary, foregroundColor: scheme.onSecondary, minimumSize: minTap, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12))),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(style: OutlinedButton.styleFrom(minimumSize: minTap, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)))),
    textButtonTheme: TextButtonThemeData(style: TextButton.styleFrom(minimumSize: minTap)),
    iconButtonTheme: IconButtonThemeData(style: IconButton.styleFrom(minimumSize: minTap)),
    progressIndicatorTheme: ProgressIndicatorThemeData(color: scheme.primary, linearTrackColor: scheme.surfaceContainerHighest),
    dividerTheme: DividerThemeData(color: scheme.outline, space: 1),
    snackBarTheme: SnackBarThemeData(behavior: SnackBarBehavior.floating, backgroundColor: scheme.surfaceContainerHighest, contentTextStyle: TextStyle(fontFamily: appFontFamily, color: scheme.onSurface), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(OlyTokens.rLg))),
  );
}
