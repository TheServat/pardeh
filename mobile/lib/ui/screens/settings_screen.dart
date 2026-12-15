import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
import '../auth_controller.dart';
import '../l10n/app_localizations.dart';
import '../player/subtitle_sheets.dart';
import '../layout/adaptive.dart';
import '../providers.dart';
import '../theme/app_theme.dart';
import '../widgets/motion.dart';
import '../widgets/oly_widgets.dart';
import 'guide_screen.dart';

class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final locale = ref.watch(localeProvider).value ?? 'fa';
    final theme = ref.watch(themeModeProvider).value ?? 'system';
    final user = ref.watch(authControllerProvider).user;
    final initial = (user?.name.trim().isNotEmpty ?? false) ? String.fromCharCode(user!.name.trim().runes.first) : 'O';
    return Scaffold(
      body: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
              children: [
                Padding(padding: const EdgeInsets.fromLTRB(4, 0, 4, 14), child: Semantics(header: true, child: Text(l.settings, style: t.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)))),
                if (user != null)
                  Reveal(
                    child: DecoratedBox(
                      decoration: BoxDecoration(gradient: OlyTokens.brand, borderRadius: BorderRadius.circular(OlyTokens.rXl), boxShadow: OlyTokens.glow(OlyColors.darkIndigo)),
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Row(children: [
                          CircleAvatar(radius: 26, backgroundColor: Colors.white24, child: Text(initial.toUpperCase(), style: const TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.w800))),
                          const SizedBox(width: 14),
                          Expanded(
                            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                              Text(l.signedInAs(user.name), style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: 16), maxLines: 2, overflow: TextOverflow.ellipsis),
                              if (user.email != null) Text(user.email!, style: const TextStyle(color: Colors.white70, fontSize: 13), textDirection: TextDirection.ltr),
                            ]),
                          ),
                        ]),
                      ),
                    ),
                  ),
                _Group(
                  index: 1,
                  title: l.appearance,
                  children: [
                    _Labeled(label: l.language, child: SegmentedPill<String>(compact: true, options: [('fa', l.persian), ('en', l.english)], selected: locale, onChanged: (v) => ref.read(localeProvider.notifier).set(v))),
                    _Labeled(label: l.theme, child: SegmentedPill<String>(compact: true, options: [('system', l.themeSystem), ('light', l.themeLight), ('dark', l.themeDark)], selected: theme, onChanged: (v) => ref.read(themeModeProvider.notifier).set(v))),
                  ],
                ),
                _Group(
                  index: 2,
                  title: l.subtitleMode,
                  children: [_Tile(icon: Icons.closed_caption_rounded, title: l.subtitleSettings, subtitle: l.subtitleSettingsHint, onTap: () => showSubtitleSettings(context))],
                ),
                _Group(
                  index: 3,
                  title: l.help,
                  children: [
                    _Tile(icon: Icons.menu_book_outlined, title: l.guideTitle, subtitle: l.guideHint, onTap: () => Navigator.of(context).push(appRoute<void>(context, (_) => const GuideScreen()))),
                    _Tile(icon: Icons.slideshow_rounded, title: l.replayIntro, subtitle: l.replayIntroBody, onTap: () => showIntro(context, ref)),
                  ],
                ),
                _Group(
                  index: 4,
                  title: l.account,
                  children: [_Tile(icon: Icons.logout_rounded, title: l.signOut, danger: true, onTap: () => _confirmSignOut(context, ref))],
                ),
                Padding(padding: const EdgeInsets.only(top: 8), child: Center(child: Text('Pisheyar · ${l.versionLabel(AppConfig.appVersion)}', style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant)))),
              ],
            ),
          ),
        ),
    );
  }

  Future<void> _confirmSignOut(BuildContext context, WidgetRef ref) async {
    final l = L10n.of(context);
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        content: Text(l.signOutConfirm),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: Text(l.cancel)),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: Text(l.signOut)),
        ],
      ),
    );
    if (ok == true) await ref.read(authControllerProvider.notifier).signOut();
  }
}

class _Group extends StatelessWidget {
  const _Group({required this.title, required this.children, required this.index});

  final String title;
  final List<Widget> children;
  final int index;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Reveal(
      index: index,
      child: Padding(
        padding: const EdgeInsets.only(top: 22),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Padding(padding: const EdgeInsets.fromLTRB(6, 0, 6, 8), child: Text(title, style: t.textTheme.labelLarge?.copyWith(color: t.colorScheme.onSurfaceVariant, fontWeight: FontWeight.w700))),
          DecoratedBox(
            decoration: BoxDecoration(color: t.colorScheme.surface, borderRadius: BorderRadius.circular(OlyTokens.rLg), border: Border.all(color: t.colorScheme.outline.withValues(alpha: 0.7))),
            child: ClipRRect(
              borderRadius: BorderRadius.circular(OlyTokens.rLg),
              child: Column(children: [for (final (i, c) in children.indexed) ...[if (i > 0) const Divider(height: 1), c]]),
            ),
          ),
        ]),
      ),
    );
  }
}

class _Labeled extends StatelessWidget {
  const _Labeled({required this.label, required this.child});

  final String label;
  final Widget child;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(label, style: Theme.of(context).textTheme.titleSmall), const SizedBox(height: 10), child]),
      );
}

class _Tile extends StatelessWidget {
  const _Tile({required this.icon, required this.title, required this.onTap, this.subtitle, this.danger = false});

  final IconData icon;
  final String title;
  final String? subtitle;
  final VoidCallback onTap;
  final bool danger;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final color = danger ? t.colorScheme.error : t.colorScheme.primary;
    return Semantics(
      button: true,
      label: subtitle == null ? title : '$title. $subtitle',
      excludeSemantics: true,
      child: FocusRing(
        radius: 0,
        child: InkWell(
          onTap: onTap,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 64),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
              child: Row(children: [
                Container(width: 40, height: 40, decoration: BoxDecoration(color: color.withValues(alpha: 0.14), borderRadius: BorderRadius.circular(12)), child: Icon(icon, color: color)),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(title, style: t.textTheme.titleSmall?.copyWith(color: danger ? t.colorScheme.error : null)),
                    if (subtitle != null) Text(subtitle!, style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant), maxLines: 2, overflow: TextOverflow.ellipsis),
                  ]),
                ),
                if (!danger) Icon(Directionality.of(context) == TextDirection.rtl ? Icons.chevron_left_rounded : Icons.chevron_right_rounded, color: t.colorScheme.onSurfaceVariant),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}
