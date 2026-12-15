import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../domain/entities.dart';
import '../l10n/app_localizations.dart';
import '../widgets/format.dart';
import '../providers.dart';
import '../layout/adaptive.dart';
import '../theme/app_theme.dart';
import '../widgets/error_text.dart';
import '../widgets/motion.dart';
import '../widgets/oly_widgets.dart';
import 'player_port.dart';
import 'subtitle_overlay.dart';

String modeLabel(L10n l, SubtitleMode m) => switch (m) {
      SubtitleMode.dual => l.subtitlesDual,
      SubtitleMode.en => l.subtitlesEn,
      SubtitleMode.fa => l.subtitlesFa,
      SubtitleMode.off => l.subtitlesOff,
    };

/// Short label for the mode pill (the long names would not fit four across a phone).
String modeShort(L10n l, SubtitleMode m) => switch (m) {
      SubtitleMode.dual => l.modeDualShort,
      SubtitleMode.en => 'EN',
      SubtitleMode.fa => 'فا',
      SubtitleMode.off => l.subtitlesOff,
    };

/// Subtitle mode switcher: dual, English, Persian, off, with a sliding indicator.
class SubtitleModePill extends ConsumerWidget {
  const SubtitleModePill({super.key, this.compact = false});

  final bool compact;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final prefs = ref.watch(subtitlePrefsProvider).value ?? const SubtitlePrefs();
    return SegmentedPill<SubtitleMode>(
      compact: compact,
      options: [for (final m in SubtitleMode.values) (m, compact ? modeShort(l, m) : modeLabel(l, m))],
      selected: prefs.mode,
      onChanged: (m) => ref.read(subtitlePrefsProvider.notifier).change((p) => p.copyWith(mode: m)),
    );
  }
}

Future<void> showSubtitleSettings(BuildContext context) => showOlySheet<void>(context, (_) => const _SettingsBody());

class _SettingsBody extends ConsumerWidget {
  const _SettingsBody();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final prefs = ref.watch(subtitlePrefsProvider).value ?? const SubtitlePrefs();
    final ctl = ref.read(subtitlePrefsProvider.notifier);
    final styles = [(SubtitleStyle.box, l.styleBox), (SubtitleStyle.soft, l.styleSoft), (SubtitleStyle.shadow, l.styleShadow)];
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Icon(Icons.closed_caption_rounded, color: t.colorScheme.primary),
          const SizedBox(width: 10),
          Text(l.subtitleSettings, style: t.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
        ]),
        const SizedBox(height: 14),
        const SubtitleModePill(),
        const SizedBox(height: 16),
        _Preview(prefs: prefs),
        const SizedBox(height: 16),
        Text(l.subtitleStyle, style: t.textTheme.labelLarge),
        const SizedBox(height: 8),
        Row(children: [
          for (final (s, label) in styles)
            Expanded(
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 4),
                child: _StyleCard(label: label, style: s, selected: prefs.style == s, onTap: () {
                  Haptics.select();
                  ctl.change((p) => p.copyWith(style: s));
                }),
              ),
            ),
        ]),
        const SizedBox(height: 8),
        _LabeledSlider(label: l.textSize, value: prefs.textScale, min: SubtitlePrefs.minScale, max: SubtitlePrefs.maxScale, valueText: l.percentValue((prefs.textScale * 100).round()), onChanged: (v) => ctl.change((p) => p.copyWith(textScale: v))),
        _LabeledSlider(label: l.subtitlePosition, value: prefs.bottomFraction, min: SubtitlePrefs.minBottom, max: SubtitlePrefs.maxBottom, valueText: l.percentValue((prefs.bottomFraction * 100).round()), onChanged: (v) => ctl.change((p) => p.copyWith(bottomFraction: v))),
        const SizedBox(height: 4),
        Text(l.settingsHint, style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant)),
      ]),
    );
  }
}

/// A fixed sample line drawn like the real overlay, so size, position and style changes show instantly.
class _Preview extends StatelessWidget {
  const _Preview({required this.prefs});

  final SubtitlePrefs prefs;

  @override
  Widget build(BuildContext context) => Semantics(
        excludeSemantics: true,
        child: ClipRRect(
          borderRadius: BorderRadius.circular(OlyTokens.rLg),
          child: AspectRatio(
            aspectRatio: 16 / 7,
            child: DecoratedBox(
              decoration: const BoxDecoration(gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xFF2B2670), Color(0xFF0E0C24), Color(0xFF5A3A1C)])),
              child: IgnorePointer(
                child: SubtitleOverlay(
                  subtitles: SubtitleSet(en: [Cue(0, 1000, 'Every morning the forest wakes up.')], fa: [Cue(0, 1000, 'هر صبح جنگل بیدار می‌شود.')]),
                  prefs: prefs,
                  positionMs: 500,
                  onWordTap: (_) {},
                ),
              ),
            ),
          ),
        ),
      );
}

class _StyleCard extends StatelessWidget {
  const _StyleCard({required this.label, required this.style, required this.selected, required this.onTap});

  final String label;
  final SubtitleStyle style;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final bg = switch (style) {
      SubtitleStyle.box => const Color(0xC7080618),
      SubtitleStyle.soft => const Color(0x66080618),
      SubtitleStyle.shadow => Colors.transparent,
    };
    return Semantics(
      button: true,
      selected: selected,
      label: label,
      excludeSemantics: true,
      child: FocusRing(
        radius: 14,
        child: InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: onTap,
          child: AnimatedContainer(
            duration: motion(context, const Duration(milliseconds: 220)),
            curve: OlyCurves.ease,
            constraints: const BoxConstraints(minHeight: 84),
            padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(borderRadius: BorderRadius.circular(14), border: Border.all(color: selected ? t.colorScheme.primary : t.colorScheme.outline, width: selected ? 2 : 1), color: selected ? t.colorScheme.primary.withValues(alpha: 0.12) : null),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Container(
                height: 36,
                alignment: Alignment.center,
                decoration: BoxDecoration(borderRadius: BorderRadius.circular(8), gradient: const LinearGradient(colors: [Color(0xFF3A3590), Color(0xFF7A5230)])),
                child: DecoratedBox(
                  decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(5)),
                  child: Padding(padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1), child: Text('Aa آ', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w700, shadows: style == SubtitleStyle.shadow ? const [Shadow(blurRadius: 4), Shadow(blurRadius: 8)] : null))),
                ),
              ),
              const SizedBox(height: 6),
              Text(label, style: t.textTheme.labelMedium?.copyWith(fontWeight: selected ? FontWeight.w700 : FontWeight.w500)),
            ]),
          ),
        ),
      ),
    );
  }
}

class _LabeledSlider extends StatelessWidget {
  const _LabeledSlider({required this.label, required this.value, required this.min, required this.max, required this.valueText, required this.onChanged});

  final String label;
  final double value;
  final double min;
  final double max;
  final String valueText;
  final ValueChanged<double> onChanged;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Padding(
        padding: const EdgeInsets.only(top: 6),
        child: Row(children: [
          Expanded(child: Text(label, style: t.textTheme.labelLarge)),
          DecoratedBox(decoration: BoxDecoration(color: t.colorScheme.surfaceContainerHighest, borderRadius: BorderRadius.circular(8)), child: Padding(padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2), child: Text(valueText, style: t.textTheme.labelMedium))),
        ]),
      ),
      Slider(value: value.clamp(min, max).toDouble(), min: min, max: max, label: valueText, semanticFormatterCallback: (_) => valueText, onChanged: onChanged),
    ]);
  }
}

/// What the "more" sheet needs from the player screen. Actions close the sheet first.
class PlayerToolsConfig {
  const PlayerToolsConfig({
    required this.snapshot,
    required this.onSpeed,
    required this.looping,
    required this.onLoop,
    required this.abStage,
    required this.onAb,
    required this.onLock,
    required this.onCommunity,
    required this.onOpenYouTube,
    this.onTranscript,
  });

  final ValueListenable<PlayerSnapshot> snapshot;
  final ValueChanged<double> onSpeed;
  final bool looping;
  final VoidCallback onLoop;

  /// 0: no point set, 1: A set, 2: A and B set.
  final int abStage;
  final VoidCallback onAb;
  final VoidCallback onLock;
  final VoidCallback onCommunity;
  final VoidCallback onOpenYouTube;
  final VoidCallback? onTranscript;
}

const List<double> playbackSpeeds = [0.5, 0.75, 1, 1.25, 1.5, 2];

Future<void> showPlayerTools(BuildContext context, PlayerToolsConfig cfg) => showOlySheet<void>(context, (c) => _ToolsBody(cfg: cfg));

/// Speed picker only (opened from the speed chip on the video).
Future<void> showSpeedSheet(BuildContext context, ValueListenable<PlayerSnapshot> snapshot, ValueChanged<double> onSpeed) =>
    showOlySheet<void>(context, (c) => Padding(padding: const EdgeInsets.fromLTRB(20, 0, 20, 20), child: _SpeedPicker(snapshot: snapshot, onSpeed: onSpeed)));

class _SpeedPicker extends StatelessWidget {
  const _SpeedPicker({required this.snapshot, required this.onSpeed});

  final ValueListenable<PlayerSnapshot> snapshot;
  final ValueChanged<double> onSpeed;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
      Text(l.playbackSpeed, style: t.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
      const SizedBox(height: 10),
      ValueListenableBuilder<PlayerSnapshot>(
        valueListenable: snapshot,
        builder: (context, s, _) => Wrap(spacing: 8, runSpacing: 8, children: [
          for (final v in playbackSpeeds)
            ChoiceChip(
              label: Text(localizeDigits('${v == v.roundToDouble() ? v.toStringAsFixed(0) : v}×', l.localeName), textDirection: TextDirection.ltr),
              selected: s.speed == v,
              materialTapTargetSize: MaterialTapTargetSize.padded,
              onSelected: (_) {
                Haptics.select();
                onSpeed(v);
              },
            ),
        ]),
      ),
    ]);
  }
}

class _ToolsBody extends StatelessWidget {
  const _ToolsBody({required this.cfg});

  final PlayerToolsConfig cfg;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    void close(VoidCallback f) {
      Navigator.pop(context);
      f();
    }

    final abLabel = switch (cfg.abStage) { 0 => l.abSetA, 1 => l.abSetB, _ => l.abClear };
    final tiles = [
      (Icons.repeat_one_rounded, cfg.looping ? l.stopLoop : l.loopLine, cfg.looping, () => close(cfg.onLoop)),
      (Icons.repeat_rounded, abLabel, cfg.abStage > 0, () => close(cfg.onAb)),
      (Icons.lock_outline_rounded, l.lockControls, false, () => close(cfg.onLock)),
      if (cfg.onTranscript != null) (Icons.subject_rounded, l.transcript, false, () => close(cfg.onTranscript!)),
      (Icons.groups_outlined, l.communitySubtitles, false, () => close(cfg.onCommunity)),
      (Icons.open_in_new_rounded, l.openInYouTube, false, () => close(cfg.onOpenYouTube)),
    ];
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        _SpeedPicker(snapshot: cfg.snapshot, onSpeed: cfg.onSpeed),
        const SizedBox(height: 18),
        LayoutBuilder(builder: (context, c) {
          final cols = c.maxWidth > 420 ? 3 : 2;
          final w = (c.maxWidth - 10 * (cols - 1)) / cols;
          return Wrap(spacing: 10, runSpacing: 10, children: [for (final (i, (icon, label, on, tap)) in tiles.indexed) SizedBox(width: w, child: Reveal(index: i, child: _ToolTile(icon: icon, label: label, active: on, onTap: tap)))]);
        }),
      ]),
    );
  }
}

class _ToolTile extends StatelessWidget {
  const _ToolTile({required this.icon, required this.label, required this.active, required this.onTap});

  final IconData icon;
  final String label;
  final bool active;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Pressable(
      radius: OlyTokens.rLg,
      onTap: () {
        Haptics.light();
        onTap();
      },
      semanticLabel: label,
      child: Ink(
        decoration: BoxDecoration(color: active ? t.colorScheme.secondary.withValues(alpha: 0.18) : t.colorScheme.surfaceContainerHighest, borderRadius: BorderRadius.circular(OlyTokens.rLg), border: Border.all(color: active ? t.colorScheme.secondary : Colors.transparent)),
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: 88),
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
              Icon(icon, color: active ? t.colorScheme.secondary : t.colorScheme.primary, size: 26),
              const SizedBox(height: 6),
              Text(label, textAlign: TextAlign.center, maxLines: 2, overflow: TextOverflow.ellipsis, style: t.textTheme.labelMedium),
            ]),
          ),
        ),
      ),
    );
  }
}

Future<void> showSourcePicker(BuildContext context, VideoSummary video) => showOlySheet<void>(context, (_) => _SourceBody(video));

class _SourceBody extends ConsumerWidget {
  const _SourceBody(this.video);

  final VideoSummary video;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final community = ref.watch(communityTracksProvider(video.youtubeId));
    final ctl = ref.read(subtitlesProvider(SubtitlesRequest(video)).notifier);
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(l.communitySubtitles, style: Theme.of(context).textTheme.titleMedium),
        const SizedBox(height: 4),
        Text(l.communityBody, style: Theme.of(context).textTheme.bodySmall),
        const SizedBox(height: 12),
        if (video.tracks.isNotEmpty)
          ListTile(
            leading: const Icon(Icons.person_outline),
            title: Text(l.ownSubtitles),
            subtitle: Text(video.languages.map((e) => e.toUpperCase()).join(', ')),
            onTap: () {
              ctl.use(video.tracks);
              Navigator.pop(context);
            },
          ),
        community.when(
          loading: () => const Padding(padding: EdgeInsets.all(16), child: Center(child: CircularProgressIndicator())),
          error: (e, _) => ListTile(leading: const Icon(Icons.error_outline), title: Text(errorMessage(l, e)), trailing: TextButton(onPressed: () => ref.invalidate(communityTracksProvider(video.youtubeId)), child: Text(l.retry))),
          data: (tracks) => tracks.isEmpty
              ? ListTile(leading: const Icon(Icons.groups_outlined), title: Text(l.communityEmpty))
              : ListTile(
                  leading: const Icon(Icons.groups_outlined),
                  title: Text(l.communityUse),
                  subtitle: Text(tracks.map((t) => t.language.toUpperCase()).join(', ')),
                  onTap: () {
                    ctl.use(tracks);
                    Navigator.pop(context);
                  },
                ),
        ),
      ]),
    );
  }
}
