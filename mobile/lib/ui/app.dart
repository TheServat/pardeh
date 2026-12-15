import 'package:flutter/services.dart';
import 'package:flutter_localizations/flutter_localizations.dart' show GlobalWidgetsLocalizations;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import 'auth_controller.dart';
import 'layout/adaptive.dart';
import 'l10n/app_localizations.dart';
import 'providers.dart';
import 'widgets/brand_background.dart';
import 'screens/onboarding_screen.dart';
import 'screens/sign_in_screen.dart';
import 'screens/home_shell.dart';
import 'theme/app_theme.dart';

class OlyApp extends ConsumerWidget {
  const OlyApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final locale = ref.watch(localeProvider).value ?? 'fa'; // Persian is the default
    final theme = ref.watch(themeModeProvider).value ?? 'system';
    return MaterialApp(
      onGenerateTitle: (c) => L10n.of(c).appName,
      debugShowCheckedModeBanner: false,
      theme: buildTheme(Brightness.light),
      darkTheme: buildTheme(Brightness.dark),
      themeMode: switch (theme) { 'light' => ThemeMode.light, 'dark' => ThemeMode.dark, _ => ThemeMode.system },
      locale: Locale(locale),
      supportedLocales: L10n.supportedLocales,
      localizationsDelegates: const [L10n.delegate, GlobalMaterialLocalizations.delegate, GlobalWidgetsLocalizations.delegate],
      builder: (context, child) => TvScope(enabled: ref.watch(isTvProvider), child: child!),
      home: const AuthGate(),
    );
  }
}

/// Chooses between the splash, sign-in and the app by the auth state. A 401 anywhere lands back on sign-in.
class AuthGate extends ConsumerWidget {
  const AuthGate({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authControllerProvider);
    // Leaving the app after sign-out must also close any open player or settings route.
    ref.listen(authControllerProvider, (prev, next) {
      if (prev?.isSignedIn == true && !next.isSignedIn) {
        Navigator.of(context).popUntil((r) => r.isFirst);
        SystemChrome.setPreferredOrientations(DeviceOrientation.values);
      }
    });
    final intro = ref.watch(introSeenProvider);
    // First run: the introduction comes before anything else, once.
    if (auth.phase != AuthPhase.restoring && intro.hasValue && intro.value == false) {
      return OnboardingScreen(onDone: () => ref.read(introSeenProvider.notifier).markSeen());
    }
    return switch (auth.phase) {
      AuthPhase.restoring => Scaffold(
        body: BrandBackground(
          child: Center(child: ClipRRect(borderRadius: BorderRadius.circular(24), child: Image.asset('assets/brand/icon.webp', width: 96, height: 96, semanticLabel: 'Pisheyar'))),
        ),
      ),
      AuthPhase.signedIn => const HomeShell(),
      _ => const SignInScreen(),
    };
  }
}
