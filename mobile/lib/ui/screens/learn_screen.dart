import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../domain/social.dart';
import '../l10n/app_localizations.dart';
import '../social_providers.dart';
import '../theme/app_theme.dart';
import '../widgets/bidi.dart';
import '../widgets/error_text.dart';
import '../widgets/format.dart';
import '../widgets/illustrations.dart';
import '../widgets/motion.dart';
import '../widgets/oly_widgets.dart';
import '../widgets/report_sheet.dart';
import '../widgets/skeleton.dart';
import '../widgets/social_widgets.dart';
import '../widgets/state_views.dart';
import '../widgets/thumbnail.dart';
import 'player_screen.dart';

IconData categoryIcon(String key) => switch (key) {
      'code' => Icons.code_rounded,
      'science' => Icons.science_outlined,
      'design' => Icons.palette_outlined,
      'music' => Icons.music_note_rounded,
      'business' => Icons.work_outline_rounded,
      'language' => Icons.translate_rounded,
      _ => Icons.school_outlined,
    };

/// Learning roadmaps: ordered video courses on any subject. Browse, search with suggestions, filter by origin and
/// category. Roadmaps are created on the website; the app follows progress and reports problems.
class LearnScreen extends ConsumerStatefulWidget {
  const LearnScreen({super.key});

  @override
  ConsumerState<LearnScreen> createState() => _LearnScreenState();
}

class _LearnScreenState extends ConsumerState<LearnScreen> {
  RoadmapOrigin? _origin;
  String? _category;
  String _search = '';
  List<String> _suggestions = const [];
  int _suggestSeq = 0;
  Timer? _debounce;
  final TextEditingController _query = TextEditingController();

  @override
  void dispose() {
    _debounce?.cancel();
    _query.dispose();
    super.dispose();
  }

  void _typing(String v) {
    _debounce?.cancel();
    final mine = ++_suggestSeq;
    _debounce = Timer(const Duration(milliseconds: 250), () async {
      final list = await ref.read(learnRepositoryProvider).suggest(v);
      // A slow answer for older text must not replace the suggestions of newer text.
      if (mounted && mine == _suggestSeq) setState(() => _suggestions = v.trim().isEmpty ? const [] : list);
    });
  }

  void _submit(String v) {
    _suggestSeq++;
    setState(() {
      _search = v.trim();
      _suggestions = const [];
    });
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final fa = Localizations.localeOf(context).languageCode == 'fa';
    final repo = ref.watch(learnRepositoryProvider);
    if (!repo.available) {
      return Scaffold(body: StateView(kind: StateKind.learn, title: l.learnSoon, body: l.learnSoonBody));
    }
    final q = RoadmapQuery(categoryId: _category, origin: _origin, search: _search);
    final roadmaps = ref.watch(roadmapsProvider(q));
    final cats = ref.watch(learnCategoriesProvider).value ?? const [];
    return Scaffold(
      body: Column(children: [
          Padding(padding: const EdgeInsets.fromLTRB(20, 12, 20, 8), child: Align(alignment: AlignmentDirectional.centerStart, child: Semantics(header: true, child: Text(l.learn, style: t.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800))))),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Column(children: [
              TextField(controller: _query, onChanged: _typing, onSubmitted: _submit, textInputAction: TextInputAction.search, decoration: InputDecoration(hintText: l.searchRoadmaps, prefixIcon: const Icon(Icons.search_rounded), suffixIcon: _query.text.isEmpty && _search.isEmpty ? null : IconButton(tooltip: l.close, icon: const Icon(Icons.close_rounded), onPressed: () {
                _query.clear();
                _submit('');
              }))),
              AnimatedSize(
                duration: motion(context, const Duration(milliseconds: 220)),
                curve: OlyCurves.ease,
                child: _suggestions.isEmpty
                    ? const SizedBox(width: double.infinity)
                    : Container(
                        margin: const EdgeInsets.only(top: 6),
                        decoration: BoxDecoration(color: t.colorScheme.surface, borderRadius: BorderRadius.circular(OlyTokens.rMd), border: Border.all(color: t.colorScheme.outline)),
                        child: Column(children: [
                          for (final s in _suggestions)
                            InkWell(
                              onTap: () {
                                _query.text = s;
                                _submit(s);
                              },
                              child: ConstrainedBox(constraints: const BoxConstraints(minHeight: 48), child: Padding(padding: const EdgeInsets.symmetric(horizontal: 14), child: Row(children: [const Icon(Icons.north_west_rounded, size: 16), const SizedBox(width: 10), Expanded(child: Text(s))]))),
                            ),
                        ]),
                      ),
              ),
            ]),
          ),
          SizedBox(
            height: 56,
            child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6), children: [
              for (final (o, label) in [(null, l.filterAll), (RoadmapOrigin.official, l.officialRoadmap), (RoadmapOrigin.community, l.communityRoadmap)])
                Padding(
                  padding: const EdgeInsetsDirectional.only(end: 8),
                  child: ChoiceChip(
                    avatar: o == RoadmapOrigin.official ? ClipOval(child: Image.asset('assets/brand/icon.webp', width: 20, height: 20)) : (o == RoadmapOrigin.community ? const Icon(Icons.groups_outlined, size: 18) : null),
                    label: Text(label),
                    selected: _origin == o,
                    materialTapTargetSize: MaterialTapTargetSize.padded,
                    onSelected: (_) {
                      Haptics.select();
                      setState(() => _origin = o);
                    },
                  ),
                ),
            ]),
          ),
          SizedBox(
            height: 52,
            child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4), children: [
              for (final c in [const LearnCategory(id: '', name: 'All', nameFa: 'همه'), ...cats])
                Padding(
                  padding: const EdgeInsetsDirectional.only(end: 8),
                  child: ChoiceChip(
                    avatar: c.id.isEmpty ? null : Icon(categoryIcon(c.icon), size: 18),
                    label: Text(c.id.isEmpty ? l.filterAll : c.label(fa)),
                    selected: (_category ?? '') == c.id,
                    materialTapTargetSize: MaterialTapTargetSize.padded,
                    onSelected: (_) {
                      Haptics.select();
                      setState(() => _category = c.id.isEmpty ? null : c.id);
                    },
                  ),
                ),
            ]),
          ),
          Expanded(
            child: roadmaps.when(
              loading: () => const _RoadmapSkeleton(),
              error: (e, _) => StateView(kind: StateKind.error, title: l.errorTitle, body: errorMessage(l, e), actionLabel: l.retry, onAction: () => ref.invalidate(roadmapsProvider(q)), background: false),
              data: (list) => RefreshIndicator(
                onRefresh: () async {
                  ref.invalidate(roadmapsProvider(q));
                  await ref.read(roadmapsProvider(q).future);
                },
                child: list.isEmpty
                    ? ListView(children: [SizedBox(height: 380, child: StateView(kind: StateKind.noResults, title: l.noMatches, body: l.noMatchesBody, background: false))])
                    : LayoutBuilder(builder: (context, c) {
                        final cols = c.maxWidth >= 900 ? 3 : (c.maxWidth >= 600 ? 2 : 1);
                        const gap = 12.0;
                        // Rows sized by their tallest card, so a card is as tall as its content and never leaves a gap.
                        final rows = (list.length / cols).ceil();
                        return ListView.separated(
                          physics: const AlwaysScrollableScrollPhysics(),
                          padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
                          itemCount: rows,
                          separatorBuilder: (_, _) => const SizedBox(height: gap),
                          itemBuilder: (context, row) => IntrinsicHeight(
                            child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                              for (var k = 0; k < cols; k++) ...[
                                if (k > 0) const SizedBox(width: gap),
                                Expanded(child: row * cols + k < list.length ? Reveal(index: row * cols + k, child: RoadmapCard(roadmap: list[row * cols + k])) : const SizedBox.shrink()),
                              ],
                            ]),
                          ),
                        );
                      }),
              ),
            ),
          ),
        ]),
    );
  }
}

class _RoadmapSkeleton extends StatelessWidget {
  const _RoadmapSkeleton();

  @override
  Widget build(BuildContext context) => ExcludeSemantics(
        child: ListView.separated(
          physics: const NeverScrollableScrollPhysics(),
          padding: const EdgeInsets.all(16),
          itemCount: 3,
          separatorBuilder: (_, _) => const SizedBox(height: 12),
          itemBuilder: (_, _) => const Column(crossAxisAlignment: CrossAxisAlignment.start, children: [AspectRatio(aspectRatio: 16 / 9, child: Skeleton(height: double.infinity, radius: 16)), SizedBox(height: 8), Skeleton(height: 14), SizedBox(height: 6), Skeleton(width: 160, height: 12)]),
        ),
      );
}

class RoadmapCard extends StatelessWidget {
  const RoadmapCard({super.key, required this.roadmap});

  final Roadmap roadmap;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final r = roadmap;
    final cover = r.coverYoutubeId == null ? null : 'https://i.ytimg.com/vi/${r.coverYoutubeId}/hqdefault.jpg';
    return Pressable(
      onTap: () => Navigator.of(context).push(appRoute<void>(context, (_) => RoadmapScreen(roadmapId: r.id))),
      semanticLabel: '${r.title}. ${r.origin == RoadmapOrigin.official ? l.officialRoadmap : '${l.communityRoadmap}: ${r.author?.name ?? ''}'}. ${l.lessonsCount(r.lessonCount)}',
      child: Ink(
        decoration: BoxDecoration(color: t.colorScheme.surface, borderRadius: BorderRadius.circular(OlyTokens.rLg), border: Border.all(color: t.colorScheme.outline.withValues(alpha: 0.7))),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(OlyTokens.rLg - 1),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            AspectRatio(
              aspectRatio: 16 / 9,
              child: Stack(fit: StackFit.expand, children: [
                Thumbnail(url: cover),
                const DecoratedBox(decoration: BoxDecoration(gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Color(0x66080618), Color(0x00080618), Color(0xB3080618)], stops: [0, 0.4, 1]))),
                PositionedDirectional(top: 8, start: 8, child: OriginBadge(official: r.origin == RoadmapOrigin.official, author: r.author, small: true)),
                PositionedDirectional(end: 10, bottom: 8, child: DecoratedBox(decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.7), borderRadius: BorderRadius.circular(8)), child: Padding(padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3), child: Row(mainAxisSize: MainAxisSize.min, children: [const Icon(Icons.format_list_numbered_rounded, size: 14, color: Colors.white), const SizedBox(width: 4), Text(l.lessonsCount(r.lessonCount), style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w700))])))),
              ]),
            ),
            Padding(
              padding: const EdgeInsets.all(12),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                ContentText(r.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: t.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w800, height: 1.35)),
                const SizedBox(height: 4),
                ContentText(r.description, maxLines: 2, overflow: TextOverflow.ellipsis, style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant, height: 1.5)),
                const SizedBox(height: 10),
                if (r.doneCount > 0) ...[
                  ClipRRect(borderRadius: BorderRadius.circular(4), child: LinearProgressIndicator(value: r.progress, minHeight: 5, backgroundColor: t.colorScheme.outline, color: t.colorScheme.secondary)),
                  const SizedBox(height: 4),
                  Text(l.lessonsDone(r.doneCount, r.lessonCount), style: t.textTheme.labelSmall?.copyWith(color: t.colorScheme.secondary, fontWeight: FontWeight.w700)),
                ] else
                  Row(children: [Icon(Icons.people_outline_rounded, size: 16, color: t.colorScheme.onSurfaceVariant), const SizedBox(width: 4), Text(compactCount(L10n.of(context), r.followers), style: t.textTheme.labelSmall)]),
                ]),
            ),
          ]),
        ),
      ),
    );
  }
}

/// A roadmap: who made it, the ordered lessons with progress, and a button that continues where you stopped.
class RoadmapScreen extends ConsumerWidget {
  const RoadmapScreen({super.key, required this.roadmapId});

  final String roadmapId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final async = ref.watch(roadmapProvider(roadmapId));
    return Scaffold(
      appBar: AppBar(
        title: Text(l.learn),
        actions: [
          IconButton(tooltip: l.report, icon: const Icon(Icons.flag_outlined), onPressed: () => showReportSheet(context, onSubmit: (r, n) => ref.read(learnRepositoryProvider).report(roadmapId, r, note: n))),
        ],
      ),
      body: async.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => StateView(kind: StateKind.error, title: l.errorTitle, body: errorMessage(l, e), actionLabel: l.retry, onAction: () => ref.invalidate(roadmapProvider(roadmapId)), background: false),
        data: (r) {
          final next = r.lessons.where((x) => !x.done).firstOrNull ?? (r.lessons.isEmpty ? null : r.lessons.first);
          void open(Lesson x) => Navigator.of(context).push(appRoute<void>(context, (_) => PlayerScreen(video: x.toVideo())));
          return Align(
            alignment: Alignment.topCenter,
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 720),
              child: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 32), children: [
                Row(children: [OriginBadge(official: r.origin == RoadmapOrigin.official, author: r.author), const Spacer(), Icon(Icons.people_outline_rounded, size: 18, color: t.colorScheme.onSurfaceVariant), const SizedBox(width: 4), Text(compactCount(L10n.of(context), r.followers), style: t.textTheme.labelMedium)]),
                const SizedBox(height: 12),
                ContentText(r.title, style: t.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800, height: 1.35)),
                const SizedBox(height: 6),
                ContentText(r.description, style: t.textTheme.bodyMedium?.copyWith(color: t.colorScheme.onSurfaceVariant, height: 1.7)),
                const SizedBox(height: 16),
                DecoratedBox(
                  decoration: BoxDecoration(color: t.colorScheme.surface, borderRadius: BorderRadius.circular(OlyTokens.rLg), border: Border.all(color: t.colorScheme.outline.withValues(alpha: 0.7))),
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                      Row(children: [Expanded(child: Text(l.lessonsDone(r.doneCount, r.lessonCount), style: t.textTheme.labelLarge?.copyWith(fontWeight: FontWeight.w800))), Text(l.percentValue((r.progress * 100).round()), style: t.textTheme.labelLarge?.copyWith(color: t.colorScheme.secondary, fontWeight: FontWeight.w800))]),
                      const SizedBox(height: 8),
                      TweenAnimationBuilder<double>(
                        tween: Tween(end: r.progress),
                        duration: motion(context, const Duration(milliseconds: 500)),
                        curve: OlyCurves.ease,
                        builder: (context, v, _) => ClipRRect(borderRadius: BorderRadius.circular(6), child: LinearProgressIndicator(value: v, minHeight: 8, backgroundColor: t.colorScheme.outline, color: t.colorScheme.secondary)),
                      ),
                      const SizedBox(height: 12),
                      FilledButton.icon(onPressed: next == null ? null : () => open(next), icon: const Icon(Icons.play_arrow_rounded), label: Text(r.doneCount == 0 ? l.startRoadmap : (r.doneCount >= r.lessonCount ? l.watchAgain : l.continueRoadmap))),
                    ]),
                  ),
                ),
                const SizedBox(height: 18),
                for (final (i, x) in r.lessons.indexed)
                  Reveal(
                    index: i,
                    child: Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: _LessonTile(
                        index: i,
                        lesson: x,
                        isNext: next?.id == x.id && !x.done,
                        onOpen: () => open(x),
                        onToggle: () async {
                          Haptics.select();
                          final ok = await ref.read(roadmapProvider(roadmapId).notifier).setDone(x.id, !x.done);
                          if (!ok && context.mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(l.actionFailed)));
                        },
                      ),
                    ),
                  ),
              ]),
            ),
          );
        },
      ),
    );
  }
}

class _LessonTile extends StatelessWidget {
  const _LessonTile({required this.index, required this.lesson, required this.isNext, required this.onOpen, required this.onToggle});

  final int index;
  final Lesson lesson;
  final bool isNext;
  final VoidCallback onOpen;
  final VoidCallback onToggle;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final green = t.brightness == Brightness.dark ? const Color(0xFF6FD69A) : const Color(0xFF17763F);
    return Pressable(
      onTap: onOpen,
      semanticLabel: '${index + 1}. ${lesson.title}, ${formatDuration(l, lesson.durationS)}${lesson.done ? ', ${l.lessonDone}' : ''}',
      child: Ink(
        decoration: BoxDecoration(color: t.colorScheme.surface, borderRadius: BorderRadius.circular(OlyTokens.rLg), border: Border.all(color: isNext ? t.colorScheme.secondary : t.colorScheme.outline.withValues(alpha: 0.7), width: isNext ? 2 : 1)),
        child: Padding(
          padding: const EdgeInsets.all(10),
          child: Row(children: [
            AnimatedContainer(
              duration: motion(context, const Duration(milliseconds: 300)),
              curve: OlyCurves.spring,
              width: 36,
              height: 36,
              alignment: Alignment.center,
              decoration: BoxDecoration(shape: BoxShape.circle, color: lesson.done ? green.withValues(alpha: 0.2) : t.colorScheme.primary.withValues(alpha: 0.16)),
              child: lesson.done ? Icon(Icons.check_rounded, color: green) : Text(localizeDigits('${index + 1}', l.localeName), style: TextStyle(color: t.colorScheme.primary, fontWeight: FontWeight.w800)),
            ),
            const SizedBox(width: 12),
            ClipRRect(borderRadius: BorderRadius.circular(8), child: SizedBox(width: 72, height: 40, child: Thumbnail(url: lesson.thumbnailUrl))),
            const SizedBox(width: 12),
            Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [ContentText(lesson.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: t.textTheme.bodyMedium?.copyWith(fontWeight: FontWeight.w700)), Text(formatDuration(l, lesson.durationS), style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant))])),
            IconButton(tooltip: lesson.done ? l.markNotDone : l.markDone, icon: Icon(lesson.done ? Icons.check_circle_rounded : Icons.check_circle_outline_rounded, color: lesson.done ? green : t.colorScheme.onSurfaceVariant), onPressed: onToggle),
          ]),
        ),
      ),
    );
  }
}
