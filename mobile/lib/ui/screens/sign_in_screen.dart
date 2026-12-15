import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../auth_controller.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../l10n/app_localizations.dart';
import '../layout/adaptive.dart';
import '../theme/app_theme.dart';
import '../widgets/brand_background.dart';
import '../widgets/illustrations.dart';
import '../widgets/motion.dart';
import 'guide_screen.dart';

class SignInScreen extends ConsumerWidget {
  const SignInScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final auth = ref.watch(authControllerProvider);
    final ctl = ref.read(authControllerProvider.notifier);
    final t = Theme.of(context);
    final tv = ref.watch(isTvProvider);
    final waiting = auth.phase == AuthPhase.waiting;
    final busy = auth.phase == AuthPhase.starting;

    final hero = Column(mainAxisSize: MainAxisSize.min, children: [
      Semantics(
        label: 'Pisheyar',
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          DecoratedBox(
            decoration: BoxDecoration(borderRadius: BorderRadius.circular(18), boxShadow: OlyTokens.glow(OlyColors.darkIndigo, a: 0.6)),
            child: ClipRRect(borderRadius: BorderRadius.circular(18), child: Image.asset('assets/brand/icon.webp', width: 64, height: 64, excludeFromSemantics: true)),
          ),
          const SizedBox(width: 14),
          const ExcludeSemantics(child: Text('Pisheyar', style: TextStyle(fontSize: 34, fontWeight: FontWeight.w800, letterSpacing: 0.5))),
        ]),
      ),
      const SizedBox(height: 22),
      ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 360),
        child: DecoratedBox(decoration: BoxDecoration(borderRadius: BorderRadius.circular(OlyTokens.rXl), boxShadow: OlyTokens.glow(OlyColors.darkIndigo, a: 0.55)), child: const MockPlayer()),
      ),
    ]);

    final panel = Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(waiting ? l.signInWaitingTitle : l.signInTitle, style: t.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800, height: 1.35), textAlign: TextAlign.center),
        const SizedBox(height: 10),
        Text(waiting ? l.signInInstructions : l.signInSubtitle, style: t.textTheme.bodyMedium?.copyWith(color: t.colorScheme.onSurfaceVariant, height: 1.7), textAlign: TextAlign.center),
        const SizedBox(height: 22),
        if (auth.notice != AuthNotice.none && !waiting) _Notice(auth.notice),
        if (waiting && auth.code != null) ...[
          _CodeCard(code: auth.code!.userCode, label: l.signInCodeLabel),
          if (tv) ...[
            const SizedBox(height: 16),
            Center(child: _QrCode(data: auth.code!.verificationUri.replace(queryParameters: {'code': auth.code!.userCode}).toString(), caption: l.signInScanHint)),
          ],
          const SizedBox(height: 16),
          FilledButton(onPressed: ctl.openBrowser, child: Text(l.signInOpenBrowser)),
          const SizedBox(height: 8),
          const Center(child: Padding(padding: EdgeInsets.all(8), child: SizedBox(width: 24, height: 24, child: CircularProgressIndicator(strokeWidth: 3)))),
          TextButton(onPressed: ctl.cancelSignIn, child: Text(l.signInCancel)),
        ] else ...[
          FilledButton(
            style: FilledButton.styleFrom(minimumSize: const Size(48, 56), textStyle: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16, fontFamily: appFontFamily)),
            onPressed: busy ? null : ctl.startSignIn,
            child: busy ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 3)) : Text(l.signInButton),
          ),
          const SizedBox(height: 14),
          Wrap(alignment: WrapAlignment.center, spacing: 8, runSpacing: 6, children: [
            for (final (icon, label) in [(Icons.g_mobiledata_rounded, 'Google'), (Icons.send_rounded, 'Telegram'), (Icons.chat_bubble_outline_rounded, 'Bale')])
              ExcludeSemantics(child: DecoratedBox(decoration: BoxDecoration(border: Border.all(color: t.colorScheme.outline), borderRadius: BorderRadius.circular(999)), child: Padding(padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4), child: Row(mainAxisSize: MainAxisSize.min, children: [Icon(icon, size: 18, color: t.colorScheme.primary), const SizedBox(width: 4), Text(label, style: t.textTheme.labelMedium)])))),
          ]),
          const SizedBox(height: 8),
          Text(l.signInGoogleHint, style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant), textAlign: TextAlign.center),
          const SizedBox(height: 4),
          TextButton.icon(onPressed: () => Navigator.of(context).push(appRoute<void>(context, (_) => const GuideScreen())), icon: const Icon(Icons.help_outline_rounded, size: 18), label: Text(l.howItWorks)),
        ],
      ],
    );

    return Scaffold(
      body: BrandBackground(
        child: SafeArea(
          child: LayoutBuilder(builder: (context, c) {
            final sideBySide = c.maxWidth >= 760 && c.maxWidth > c.maxHeight;
            return Center(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(24),
                child: ConstrainedBox(
                  constraints: BoxConstraints(maxWidth: sideBySide ? 960 : 440, minHeight: sideBySide ? 0 : c.maxHeight - 48),
                  child: sideBySide
                      ? Row(crossAxisAlignment: CrossAxisAlignment.center, children: [Expanded(child: hero), const SizedBox(width: 48), Expanded(child: panel)])
                      : Column(mainAxisAlignment: MainAxisAlignment.center, children: [hero, const SizedBox(height: 28), panel]),
                ),
              ),
            );
          }),
        ),
      ),
    );
  }
}

class _Notice extends StatelessWidget {
  const _Notice(this.notice);

  final AuthNotice notice;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final text = switch (notice) {
      AuthNotice.denied => l.signInDenied,
      AuthNotice.expired => l.signInExpired,
      AuthNotice.sessionExpired => l.signInExpired,
      _ => l.signInFailed,
    };
    final t = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: 16),
      child: Semantics(
        liveRegion: true,
        child: DecoratedBox(
          decoration: BoxDecoration(color: t.colorScheme.error.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(12)),
          child: Padding(padding: const EdgeInsets.all(12), child: Text(text, style: TextStyle(color: t.colorScheme.error), textAlign: TextAlign.center)),
        ),
      ),
    );
  }
}

class _CodeCard extends StatelessWidget {
  const _CodeCard({required this.code, required this.label});

  final String code;
  final String label;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Semantics(
      label: '$label $code',
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: () => Clipboard.setData(ClipboardData(text: code)),
        child: Card(
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 20),
            child: Column(
              children: [
                Text(label, style: t.textTheme.labelMedium?.copyWith(color: t.colorScheme.onSurfaceVariant)),
                const SizedBox(height: 8),
                // Latin digits and letters read left to right even inside an RTL layout.
                Directionality(textDirection: TextDirection.ltr, child: Text(code, style: t.textTheme.headlineMedium?.copyWith(letterSpacing: 4, fontWeight: FontWeight.w700))),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// QR code of the approval page with the code filled in, for TVs: scan with the phone, sign in there, approve.
class _QrCode extends StatelessWidget {
  const _QrCode({required this.data, required this.caption});

  final String data;
  final String caption;

  @override
  Widget build(BuildContext context) => Semantics(
        label: caption,
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          // QR codes need dark modules on a light ground in both themes.
          ColoredBox(color: Colors.white, child: Padding(padding: const EdgeInsets.all(12), child: QrImageView(data: data, size: 180, backgroundColor: Colors.white))),
          const SizedBox(height: 8),
          Text(caption, style: Theme.of(context).textTheme.bodySmall, textAlign: TextAlign.center),
        ]),
      );
}
