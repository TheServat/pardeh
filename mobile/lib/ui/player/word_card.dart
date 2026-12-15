import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../domain/entities.dart';
import '../l10n/app_localizations.dart';
import '../providers.dart';
import '../theme/app_theme.dart';
import 'subtitle_overlay.dart';

/// Content of the bottom sheet shown over the paused video: the tapped word, its dictionary meaning when the data
/// exists, and the translation of its line (the same cue in the other language).
class WordCard extends ConsumerWidget {
  const WordCard({super.key, required this.tap, required this.onClose, this.onLoop});

  final WordTap tap;
  final VoidCallback onClose;

  /// Repeat the line this word is in.
  final VoidCallback? onLoop;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final rtlWord = tap.language == 'fa';
    final meaning = ref.watch(wordMeaningProvider((tap.word.toLowerCase(), tap.language)));
    return Semantics(
      container: true,
      liveRegion: true,
      child: Padding(
        padding: const EdgeInsetsDirectional.fromSTEB(20, 0, 8, 20),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Text(l.wordCardTitle, style: t.textTheme.labelMedium?.copyWith(color: t.colorScheme.onSurfaceVariant))),
            IconButton(tooltip: l.close, icon: const Icon(Icons.close), onPressed: onClose),
          ]),
          Padding(
            padding: const EdgeInsetsDirectional.only(end: 12),
            child: Directionality(
              textDirection: rtlWord ? TextDirection.rtl : TextDirection.ltr,
              child: SizedBox(
                width: double.infinity,
                child: Wrap(crossAxisAlignment: WrapCrossAlignment.center, spacing: 10, children: [
                  Text(tap.word, style: t.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
                  meaning.maybeWhen(data: (m) => m?.phonetic == null ? const SizedBox.shrink() : Text(m!.phonetic!, textDirection: TextDirection.ltr, style: t.textTheme.bodyMedium?.copyWith(color: t.colorScheme.onSurfaceVariant)), orElse: () => const SizedBox.shrink()),
                  meaning.maybeWhen(
                    data: (m) => m?.partOfSpeech == null ? const SizedBox.shrink() : DecoratedBox(decoration: BoxDecoration(color: t.colorScheme.primary.withValues(alpha: 0.16), borderRadius: BorderRadius.circular(8)), child: Padding(padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2), child: Text(m!.partOfSpeech!, style: t.textTheme.labelSmall?.copyWith(color: t.colorScheme.primary, fontWeight: FontWeight.w700)))),
                    orElse: () => const SizedBox.shrink(),
                  ),
                ]),
              ),
            ),
          ),
          const SizedBox(height: 12),
          meaning.when(
            loading: () => const Padding(padding: EdgeInsets.symmetric(vertical: 8), child: SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))),
            error: (_, _) => const SizedBox.shrink(),
            data: (m) => m == null ? const SizedBox.shrink() : _MeaningBlock(m: m, rtlWord: rtlWord),
          ),
          Padding(
            padding: const EdgeInsetsDirectional.only(end: 12),
            child: DecoratedBox(
              decoration: BoxDecoration(color: t.colorScheme.surfaceContainerHighest, borderRadius: BorderRadius.circular(OlyTokens.rLg)),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(l.wordCardTranslation, style: t.textTheme.labelSmall?.copyWith(color: t.colorScheme.onSurfaceVariant)),
                  const SizedBox(height: 4),
                  if (tap.counterpart != null)
                    Directionality(textDirection: rtlWord ? TextDirection.ltr : TextDirection.rtl, child: SizedBox(width: double.infinity, child: Text(tap.counterpart!, style: t.textTheme.bodyLarge)))
                  else
                    Text(l.wordCardNone, style: t.textTheme.bodyMedium?.copyWith(color: t.colorScheme.onSurfaceVariant)),
                ]),
              ),
            ),
          ),
          if (onLoop != null)
            Padding(
              padding: const EdgeInsetsDirectional.only(top: 12, end: 12),
              child: OutlinedButton.icon(onPressed: onLoop, icon: const Icon(Icons.repeat_one_rounded), label: Text(l.loopLine)),
            ),
        ]),
      ),
    );
  }
}

class _MeaningBlock extends StatelessWidget {
  const _MeaningBlock({required this.m, required this.rtlWord});

  final WordMeaning m;
  final bool rtlWord;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Padding(
      padding: const EdgeInsetsDirectional.only(bottom: 12, end: 12),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Directionality(textDirection: rtlWord ? TextDirection.ltr : TextDirection.rtl, child: SizedBox(width: double.infinity, child: Text(m.meaning, style: t.textTheme.titleMedium?.copyWith(color: t.colorScheme.secondary, fontWeight: FontWeight.w700)))),
        if (m.example != null) ...[
          const SizedBox(height: 4),
          Text(m.example!, style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant, fontStyle: FontStyle.italic)),
        ],
      ]),
    );
  }
}
