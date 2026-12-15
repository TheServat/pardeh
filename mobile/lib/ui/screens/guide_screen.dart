import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../l10n/app_localizations.dart';
import '../layout/adaptive.dart';
import '../theme/app_theme.dart';
import '../widgets/format.dart';
import '../widgets/illustrations.dart';
import '../widgets/motion.dart';
import '../widgets/oly_widgets.dart';
import '../widgets/state_views.dart';
import 'guide_content.dart';
import 'onboarding_screen.dart';

/// Opens the introduction again (from the guide, settings and empty states).
Future<void> showIntro(BuildContext context, WidgetRef ref) => Navigator.of(context).push(appRoute<void>(context, (c) => OnboardingScreen(onDone: () => Navigator.of(c).pop())));

/// Searchable help: every topic is a card that opens in place; troubleshooting answers questions.
class GuideScreen extends ConsumerStatefulWidget {
  const GuideScreen({super.key, this.initialTopic});

  final String? initialTopic;

  @override
  ConsumerState<GuideScreen> createState() => _GuideScreenState();
}

class _GuideScreenState extends ConsumerState<GuideScreen> {
  final TextEditingController _q = TextEditingController();
  late String? _open = widget.initialTopic ?? 'what';

  @override
  void dispose() {
    _q.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final fa = Localizations.localeOf(context).languageCode == 'fa';
    final q = _q.text.trim().toLowerCase();
    final all = guideSections(fa: fa);
    final shown = [for (final s in all) if (q.isEmpty || s.haystack.contains(q)) s];
    return Scaffold(
      appBar: AppBar(title: Text(l.guideTitle)),
      body: Align(
        alignment: Alignment.topCenter,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 720),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 32),
            children: [
              TextField(controller: _q, onChanged: (_) => setState(() {}), decoration: InputDecoration(hintText: l.searchGuide, prefixIcon: const Icon(Icons.search_rounded), suffixIcon: q.isEmpty ? null : IconButton(tooltip: l.close, icon: const Icon(Icons.close_rounded), onPressed: () => setState(_q.clear)))),
              const SizedBox(height: 14),
              if (q.isEmpty)
                Reveal(
                  child: Padding(
                    padding: const EdgeInsets.only(bottom: 14),
                    child: Pressable(
                      radius: OlyTokens.rXl,
                      onTap: () => showIntro(context, ref),
                      semanticLabel: l.replayIntro,
                      child: Ink(
                        decoration: BoxDecoration(gradient: OlyTokens.brand, borderRadius: BorderRadius.circular(OlyTokens.rXl), boxShadow: OlyTokens.glow(OlyColors.darkIndigo)),
                        child: Padding(
                          padding: const EdgeInsets.all(16),
                          child: Row(children: [
                            const Icon(Icons.slideshow_rounded, color: Colors.white, size: 30),
                            const SizedBox(width: 14),
                            Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(l.replayIntro, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: 16)), Text(l.replayIntroBody, style: const TextStyle(color: Colors.white70, fontSize: 12.5, height: 1.5))])),
                            Icon(Directionality.of(context) == TextDirection.rtl ? Icons.chevron_left_rounded : Icons.chevron_right_rounded, color: Colors.white),
                          ]),
                        ),
                      ),
                    ),
                  ),
                ),
              if (shown.isEmpty)
                SizedBox(height: 360, child: StateView(kind: StateKind.noResults, title: l.noMatches, body: l.noMatchesBody, background: false))
              else
                for (final (i, s) in shown.indexed)
                  Reveal(
                    index: i,
                    child: Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: _TopicCard(section: s, open: q.isNotEmpty || _open == s.id, onToggle: () {
                        Haptics.select();
                        setState(() => _open = _open == s.id ? null : s.id);
                      }),
                    ),
                  ),
            ],
          ),
        ),
      ),
    );
  }
}

class _TopicCard extends StatelessWidget {
  const _TopicCard({required this.section, required this.open, required this.onToggle});

  final GuideSection section;
  final bool open;
  final VoidCallback onToggle;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(color: t.colorScheme.surface, borderRadius: BorderRadius.circular(OlyTokens.rLg), border: Border.all(color: open ? t.colorScheme.primary.withValues(alpha: 0.6) : t.colorScheme.outline.withValues(alpha: 0.7))),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Semantics(
          button: true,
          expanded: open,
          label: section.title,
          excludeSemantics: true,
          child: FocusRing(
            child: InkWell(
              borderRadius: BorderRadius.circular(OlyTokens.rLg),
              onTap: onToggle,
              child: ConstrainedBox(
                constraints: const BoxConstraints(minHeight: 64),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                  child: Row(children: [
                    Container(width: 40, height: 40, decoration: BoxDecoration(color: t.colorScheme.primary.withValues(alpha: 0.16), borderRadius: BorderRadius.circular(12)), child: Icon(section.icon, color: t.colorScheme.primary)),
                    const SizedBox(width: 12),
                    Expanded(child: Text(section.title, style: t.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w800))),
                    AnimatedRotation(turns: open ? 0.5 : 0, duration: motion(context, const Duration(milliseconds: 300)), curve: OlyCurves.spring, child: const Icon(Icons.expand_more_rounded)),
                  ]),
                ),
              ),
            ),
          ),
        ),
        AnimatedSize(
          duration: motion(context, const Duration(milliseconds: 320)),
          curve: OlyCurves.ease,
          alignment: Alignment.topCenter,
          child: !open
              ? const SizedBox(width: double.infinity)
              : Padding(
                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(section.summary, style: t.textTheme.bodyMedium?.copyWith(height: 1.8, fontWeight: FontWeight.w600)),
                    const SizedBox(height: 10),
                    for (final (i, step) in section.steps.indexed)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Container(width: 24, height: 24, alignment: Alignment.center, decoration: BoxDecoration(shape: BoxShape.circle, color: t.colorScheme.secondary.withValues(alpha: 0.2)), child: Text(localizeDigits('${i + 1}', L10n.of(context).localeName), style: TextStyle(color: t.brightness == Brightness.dark ? OlyColors.cta : const Color(0xFFA34A04), fontWeight: FontWeight.w800, fontSize: 12))),
                          const SizedBox(width: 10),
                          Expanded(child: Text(step, style: t.textTheme.bodyMedium?.copyWith(height: 1.8))),
                        ]),
                      ),
                    for (final (q, a) in section.qa)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 12),
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(q, style: t.textTheme.bodyMedium?.copyWith(fontWeight: FontWeight.w800, color: t.colorScheme.primary)),
                          const SizedBox(height: 2),
                          Text(a, style: t.textTheme.bodyMedium?.copyWith(height: 1.8)),
                        ]),
                      ),
                  ]),
                ),
        ),
      ]),
    );
  }
}
