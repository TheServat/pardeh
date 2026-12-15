import 'dart:math';

import 'package:material_ui/material_ui.dart';

import '../l10n/app_localizations.dart';
import '../theme/app_theme.dart';
import '../widgets/brand_background.dart';
import '../widgets/illustrations.dart';
import '../widgets/motion.dart';

class _Page {
  const _Page(this.title, this.body, this.art);

  final String title;
  final String body;
  final Widget Function(BuildContext) art;
}

List<_Page> _pages(bool fa) => fa
    ? [
        _Page('زیرنویس دوزبانه، دربارهٔ هر موضوعی', 'ویدیوهای انگلیسی را با زیرنویس فارسی و انگلیسی هم‌زمان ببینید؛ از برنامه‌نویسی و علوم تا طراحی، موسیقی و کسب‌وکار.', (_) => const _ArtPlayer()),
        _Page('زیرنویس را روی رایانه می‌سازید', 'برنامهٔ رایانهٔ پیشه‌یار را از pisheyar.com نصب کنید، پیوند یوتیوب را بچسبانید، مدل گفتار و ترجمه را انتخاب کنید و تا پایان کار صبر کنید.', (_) => const _ArtDesktop()),
        _Page('با همان حساب وارد شوید', 'با ایمیل، گوگل، تلگرام یا بله وارد شوید و کد این گوشی را در مرورگر تأیید کنید. ویدیو چند ثانیه بعد اینجا می‌آید.', (_) => const _ArtSignIn()),
        _Page('ابزار یادگیری روی تصویر', 'روی واژه بزنید تا معنی‌اش را ببینید، یک خط را تکرار کنید، سرعت را کم کنید و متن کامل را دنبال کنید. افقی که بچرخید تمام‌صفحه می‌شود.', (_) => const _ArtTools()),
        _Page('جامعه، مسیرهای یادگیری و همگام‌سازی', 'از زیرنویس‌های اشتراکی دیگران استفاده کنید، نقشه‌راه‌های ویدیویی را دنبال کنید و روی هر دستگاه از همان جا که مانده‌اید ادامه دهید.', (_) => const _ArtCommunity()),
      ]
    : [
        _Page('Dual subtitles, any subject', 'Watch English videos with English and Persian subtitles at the same time, from programming and science to design, music and business.', (_) => const _ArtPlayer()),
        _Page('You make the subtitles on the computer', 'Install the Pisheyar desktop app from pisheyar.com, paste a YouTube link, choose the speech and translation models, and wait for the job to finish.', (_) => const _ArtDesktop()),
        _Page('Sign in with the same account', 'Sign in with email, Google, Telegram or Bale and approve this phone\'s code in the browser. The video shows up here a few seconds later.', (_) => const _ArtSignIn()),
        _Page('Study tools over the video', 'Tap a word for its meaning, repeat a line, slow the video down and follow the full transcript. Turn the phone for full screen.', (_) => const _ArtTools()),
        _Page('Community, learning paths and sync', 'Use subtitles other people shared, follow video roadmaps, and continue on any device from where you stopped.', (_) => const _ArtCommunity()),
      ];

/// First-run introduction: five swipeable pages with pictures, skippable, shown once and re-openable from the guide.
class OnboardingScreen extends StatefulWidget {
  const OnboardingScreen({super.key, required this.onDone});

  final VoidCallback onDone;

  @override
  State<OnboardingScreen> createState() => _OnboardingScreenState();
}

class _OnboardingScreenState extends State<OnboardingScreen> {
  final PageController _pc = PageController();
  int _i = 0;

  @override
  void dispose() {
    _pc.dispose();
    super.dispose();
  }

  void _next(int count) {
    if (_i >= count - 1) {
      widget.onDone();
    } else {
      _pc.nextPage(duration: motion(context, const Duration(milliseconds: 420)), curve: OlyCurves.ease);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final pages = _pages(Localizations.localeOf(context).languageCode == 'fa');
    final last = _i == pages.length - 1;
    return Scaffold(
      body: BrandBackground(
        child: SafeArea(
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 560),
              child: Column(children: [
                Align(
                  alignment: AlignmentDirectional.centerEnd,
                  child: Padding(padding: const EdgeInsets.all(8), child: AnimatedOpacity(opacity: last ? 0 : 1, duration: motion(context, const Duration(milliseconds: 200)), child: IgnorePointer(ignoring: last, child: TextButton(onPressed: widget.onDone, child: Text(l.skip))))),
                ),
                Expanded(
                  child: PageView.builder(
                    controller: _pc,
                    itemCount: pages.length,
                    onPageChanged: (i) => setState(() => _i = i),
                    itemBuilder: (context, i) => LayoutBuilder(
                      builder: (context, c) => SingleChildScrollView(
                        padding: const EdgeInsets.symmetric(horizontal: 28),
                        child: ConstrainedBox(
                          constraints: BoxConstraints(minHeight: c.maxHeight),
                          child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                            SizedBox(height: min(c.maxHeight * 0.5, 280.0).toDouble(), child: Center(child: pages[i].art(context))),
                            const SizedBox(height: 24),
                            Semantics(header: true, child: Text(pages[i].title, textAlign: TextAlign.center, style: t.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800, height: 1.35))),
                            const SizedBox(height: 12),
                            Text(pages[i].body, textAlign: TextAlign.center, style: t.textTheme.bodyLarge?.copyWith(color: t.colorScheme.onSurfaceVariant, height: 1.8)),
                          ]),
                        ),
                      ),
                    ),
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(24, 8, 24, 20),
                  child: Row(children: [
                    Semantics(
                      label: '${_i + 1} / ${pages.length}',
                      child: Row(children: [
                        for (var k = 0; k < pages.length; k++)
                          AnimatedContainer(
                            duration: motion(context, const Duration(milliseconds: 320)),
                            curve: OlyCurves.spring,
                            margin: const EdgeInsetsDirectional.only(end: 6),
                            width: k == _i ? 26 : 8,
                            height: 8,
                            decoration: BoxDecoration(color: k == _i ? t.colorScheme.secondary : t.colorScheme.outline, borderRadius: BorderRadius.circular(8)),
                          ),
                      ]),
                    ),
                    const Spacer(),
                    FilledButton(onPressed: () => _next(pages.length), child: Text(last ? l.getStarted : l.next)),
                  ]),
                ),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}

class _ArtPlayer extends StatelessWidget {
  const _ArtPlayer();

  @override
  Widget build(BuildContext context) => DecoratedBox(
        decoration: BoxDecoration(borderRadius: BorderRadius.circular(OlyTokens.rXl), boxShadow: OlyTokens.glow(OlyColors.darkIndigo, a: 0.5)),
        child: const MockPlayer(),
      );
}

class _ArtDesktop extends StatelessWidget {
  const _ArtDesktop();

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    Widget field(String text, {IconData? icon}) => Container(
          margin: const EdgeInsets.only(bottom: 6),
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
          decoration: BoxDecoration(color: t.colorScheme.surfaceContainerHighest, borderRadius: BorderRadius.circular(8)),
          child: Row(children: [if (icon != null) Icon(icon, size: 13, color: t.colorScheme.primary), if (icon != null) const SizedBox(width: 6), Expanded(child: Text(text, maxLines: 1, overflow: TextOverflow.ellipsis, textDirection: TextDirection.ltr, style: t.textTheme.labelSmall))]),
        );
    return Row(mainAxisSize: MainAxisSize.min, children: [
      SizedBox(
        width: 190,
        child: DeviceFrame(
          label: 'Pisheyar',
          child: Column(children: [
            field('youtube.com/watch?v=…', icon: Icons.link_rounded),
            field('Speech model', icon: Icons.graphic_eq_rounded),
            field('English → فارسی', icon: Icons.translate_rounded),
            ClipRRect(borderRadius: BorderRadius.circular(4), child: const LinearProgressIndicator(value: 0.7, minHeight: 6)),
            const SizedBox(height: 4),
          ]),
        ),
      ),
      Padding(padding: const EdgeInsets.symmetric(horizontal: 8), child: Icon(Directionality.of(context) == TextDirection.rtl ? Icons.arrow_back_rounded : Icons.arrow_forward_rounded, color: t.colorScheme.secondary)),
      SizedBox(
        width: 70,
        child: DeviceFrame(
          phone: true,
          child: Column(children: [
            for (var i = 0; i < 3; i++) Container(height: 24, margin: const EdgeInsets.only(bottom: 4), decoration: BoxDecoration(gradient: i == 0 ? OlyTokens.brand : null, color: i == 0 ? null : t.colorScheme.surfaceContainerHighest, borderRadius: BorderRadius.circular(5))),
          ]),
        ),
      ),
    ]);
  }
}

class _ArtSignIn extends StatelessWidget {
  const _ArtSignIn();

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return ExcludeSemantics(
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        DecoratedBox(
          decoration: BoxDecoration(color: t.colorScheme.surface, borderRadius: BorderRadius.circular(OlyTokens.rXl), border: Border.all(color: t.colorScheme.outline), boxShadow: OlyTokens.glow(t.colorScheme.primary, a: 0.35)),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 30, vertical: 18),
            child: Directionality(textDirection: TextDirection.ltr, child: Text('K7QM-4H2X', style: t.textTheme.headlineMedium?.copyWith(letterSpacing: 4, fontWeight: FontWeight.w800, color: t.colorScheme.secondary))),
          ),
        ),
        const SizedBox(height: 16),
        Wrap(spacing: 10, children: [
          for (final (icon, label) in [(Icons.mail_outline_rounded, 'Email'), (Icons.g_mobiledata_rounded, 'Google'), (Icons.send_rounded, 'Telegram'), (Icons.chat_bubble_outline_rounded, 'Bale')])
            Chip(avatar: Icon(icon, size: 18, color: t.colorScheme.primary), label: Text(label)),
        ]),
        const SizedBox(height: 10),
        Icon(Icons.verified_rounded, color: t.brightness == Brightness.dark ? const Color(0xFF6FD69A) : const Color(0xFF17763F), size: 30),
      ]),
    );
  }
}

class _ArtTools extends StatelessWidget {
  const _ArtTools();

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Column(mainAxisSize: MainAxisSize.min, children: [
      const SizedBox(width: 260, child: MockPlayer(lines: [('Tap any word', 'روی هر واژه بزنید')])),
      const SizedBox(height: 14),
      Wrap(spacing: 8, runSpacing: 8, alignment: WrapAlignment.center, children: [
        for (final (icon, label) in [(Icons.touch_app_rounded, 'Aa'), (Icons.repeat_one_rounded, 'A-B'), (Icons.speed_rounded, '0.75×'), (Icons.subject_rounded, '≡'), (Icons.lock_outline_rounded, '')])
          DecoratedBox(
            decoration: BoxDecoration(color: t.colorScheme.surfaceContainerHighest, borderRadius: BorderRadius.circular(20)),
            child: Padding(padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6), child: Row(mainAxisSize: MainAxisSize.min, children: [Icon(icon, size: 16, color: t.colorScheme.primary), if (label.isNotEmpty) ...[const SizedBox(width: 4), Text(label, style: t.textTheme.labelSmall)]])),
          ),
      ]),
    ]);
  }
}

class _ArtCommunity extends StatelessWidget {
  const _ArtCommunity();

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    Widget row(IconData icon, String a, String b, Color c) => Container(
          margin: const EdgeInsets.only(bottom: 8),
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(color: t.colorScheme.surface, borderRadius: BorderRadius.circular(OlyTokens.rLg), border: Border.all(color: t.colorScheme.outline)),
          child: Row(children: [
            CircleAvatar(radius: 18, backgroundColor: c.withValues(alpha: 0.2), child: Icon(icon, color: c, size: 20)),
            const SizedBox(width: 10),
            Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(a, style: t.textTheme.labelLarge), Text(b, style: t.textTheme.labelSmall?.copyWith(color: t.colorScheme.onSurfaceVariant))])),
            Icon(Icons.star_rounded, color: t.colorScheme.secondary, size: 18),
          ]),
        );
    return ExcludeSemantics(
      child: SizedBox(
        width: 280,
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          row(Icons.groups_outlined, 'Community', '★ 4.8', t.colorScheme.primary),
          row(Icons.route_outlined, 'Python · 12', '3 / 12', t.colorScheme.secondary),
          row(Icons.sync_rounded, 'Phone · TV · Desktop', '12:05', t.colorScheme.primary),
        ]),
      ),
    );
  }
}
