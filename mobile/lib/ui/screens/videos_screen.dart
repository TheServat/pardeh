import 'dart:math';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/net/api_exception.dart';
import '../../domain/entities.dart';
import '../l10n/app_localizations.dart';
import '../providers.dart';
import '../theme/app_theme.dart';
import '../widgets/bidi.dart';
import '../widgets/error_text.dart';
import '../widgets/format.dart';
import '../widgets/illustrations.dart';
import '../widgets/motion.dart';
import '../widgets/oly_widgets.dart';
import '../widgets/skeleton.dart';
import '../widgets/state_views.dart';
import '../widgets/thumbnail.dart';
import 'guide_screen.dart';
import 'player_screen.dart';

enum LibraryFilter { all, inProgress, watched }

class VideosScreen extends ConsumerStatefulWidget {
  /// [onSelect] puts the player beside the list (wide layouts); without it a tap opens the player as a new page.
  const VideosScreen({super.key, this.onSelect, this.selectedRef});

  final ValueChanged<VideoSummary>? onSelect;
  final String? selectedRef;

  @override
  ConsumerState<VideosScreen> createState() => _VideosScreenState();
}

class _VideosScreenState extends ConsumerState<VideosScreen> {
  LibraryFilter _filter = LibraryFilter.all;
  bool _searching = false;
  final TextEditingController _query = TextEditingController();
  final FocusNode _searchFocus = FocusNode();

  @override
  void dispose() {
    _query.dispose();
    _searchFocus.dispose();
    super.dispose();
  }

  void _open(VideoSummary v) => widget.onSelect != null ? widget.onSelect!(v) : Navigator.of(context).push(appRoute<void>(context, (_) => PlayerScreen(video: v)));

  void _toggleSearch() {
    Haptics.select();
    setState(() {
      _searching = !_searching;
      if (!_searching) _query.clear();
    });
    if (_searching) _searchFocus.requestFocus();
  }

  List<VideoSummary> _apply(List<VideoSummary> all) {
    final q = _query.text.trim().toLowerCase();
    return [
      for (final v in all)
        if (switch (_filter) { LibraryFilter.all => true, LibraryFilter.inProgress => v.progress > 0 && !v.watched, LibraryFilter.watched => v.watched } &&
            (q.isEmpty || v.title.toLowerCase().contains(q) || (v.channel ?? '').toLowerCase().contains(q)))
          v,
    ];
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final videos = ref.watch(myVideosProvider);
    final ctl = ref.read(videoListProvider.notifier);
    void guide() => Navigator.of(context).push(appRoute<void>(context, (_) => const GuideScreen()));
    return Scaffold(
      body: Column(children: [
          _Header(
            title: l.myVideos,
            count: videos.value?.videos.length,
            searching: _searching,
            onSearch: _toggleSearch,
            controller: _query,
            focusNode: _searchFocus,
            onChanged: (_) => setState(() {}),
            hint: l.searchVideos,
            close: l.close,
          ),
          Expanded(
            child: videos.when(
              loading: () => const VideoListSkeleton(),
              error: (e, _) {
                final offline = e is ApiException && e.kind == ApiErrorKind.network;
                return _Scrollable(
                  onRefresh: ctl.refresh,
                  child: StateView(
                    kind: offline ? StateKind.offline : StateKind.error,
                    title: offline ? l.offlineEmpty : l.errorTitle,
                    body: offline ? null : errorMessage(l, e),
                    actionLabel: l.retry,
                    onAction: () => ref.invalidate(videoListProvider),
                    secondaryLabel: l.openGuide,
                    onSecondary: guide,
                  ),
                );
              },
              data: (list) {
                if (list.videos.isEmpty) {
                  return _Scrollable(
                    onRefresh: ctl.refresh,
                    child: StateView(kind: StateKind.emptyLibrary, title: l.emptyTitle, body: list.fromCache ? l.offlineEmpty : l.emptyBody, actionLabel: l.openGuide, onAction: guide, secondaryLabel: l.replayIntro, onSecondary: () => showIntro(context, ref)),
                  );
                }
                final shown = _apply(list.videos);
                final resume = list.videos.where((v) => v.progress > 0 && !v.watched).firstOrNull;
                return RefreshIndicator(
                  onRefresh: ctl.refresh,
                  child: LayoutBuilder(builder: (context, c) {
                    const pad = 16.0, gap = 12.0;
                    final wide = c.maxWidth >= 600;
                    final cols = wide ? max(2, ((c.maxWidth - pad * 2 + gap) / (320 + gap)).floor()) : 1;
                    final cardW = (c.maxWidth - pad * 2 - gap * (cols - 1)) / cols;
                    final showHero = resume != null && _filter == LibraryFilter.all && _query.text.trim().isEmpty;
                    return CustomScrollView(
                      physics: const AlwaysScrollableScrollPhysics(),
                      slivers: [
                        if (list.fromCache) SliverToBoxAdapter(child: Padding(padding: const EdgeInsets.fromLTRB(pad, 4, pad, 0), child: _OfflineBanner(text: l.offlineBanner))),
                        if (showHero) SliverToBoxAdapter(child: Padding(padding: const EdgeInsets.fromLTRB(pad, 8, pad, 4), child: Reveal(child: ResumeHero(video: resume, onTap: () => _open(resume))))),
                        SliverToBoxAdapter(child: _Filters(value: _filter, onChanged: (f) => setState(() => _filter = f))),
                        if (shown.isEmpty)
                          SliverFillRemaining(hasScrollBody: false, child: StateView(kind: StateKind.noResults, title: l.noMatches, body: l.noMatchesBody, background: false))
                        else if (cols == 1)
                          SliverPadding(
                            padding: const EdgeInsets.fromLTRB(pad, 4, pad, 24),
                            sliver: SliverList.separated(
                              itemCount: shown.length,
                              separatorBuilder: (_, _) => const SizedBox(height: 10),
                              itemBuilder: (context, i) => Reveal(index: i, child: VideoCard(video: shown[i], compact: true, selected: shown[i].ref == widget.selectedRef, onTap: () => _open(shown[i]))),
                            ),
                          )
                        else
                          SliverPadding(
                            padding: const EdgeInsets.fromLTRB(pad, 4, pad, 24),
                            sliver: SliverGrid.builder(
                              gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(crossAxisCount: cols, mainAxisSpacing: gap, crossAxisSpacing: gap, mainAxisExtent: cardW * 9 / 16 + 104),
                              itemCount: shown.length,
                              itemBuilder: (context, i) => Reveal(index: i, child: VideoCard(video: shown[i], selected: shown[i].ref == widget.selectedRef, onTap: () => _open(shown[i]))),
                            ),
                          ),
                      ],
                    );
                  }),
                );
              },
            ),
          ),
        ]),
      backgroundColor: t.scaffoldBackgroundColor,
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.title, required this.count, required this.searching, required this.onSearch, required this.controller, required this.focusNode, required this.onChanged, required this.hint, required this.close});

  final String title;
  final int? count;
  final bool searching;
  final VoidCallback onSearch;
  final TextEditingController controller;
  final FocusNode focusNode;
  final ValueChanged<String> onChanged;
  final String hint;
  final String close;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 12, 8, 4),
      child: AnimatedSwitcher(
        duration: motion(context, const Duration(milliseconds: 240)),
        switchInCurve: OlyCurves.ease,
        child: searching
            ? Row(key: const ValueKey('search'), children: [
                Expanded(child: TextField(controller: controller, focusNode: focusNode, onChanged: onChanged, textInputAction: TextInputAction.search, decoration: InputDecoration(hintText: hint, prefixIcon: const Icon(Icons.search_rounded)))),
                IconButton(tooltip: close, icon: const Icon(Icons.close_rounded), onPressed: onSearch),
              ])
            : Row(key: const ValueKey('title'), children: [
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Semantics(header: true, child: Text(title, style: t.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800))),
                    if (count != null) Text(localizeDigits('$count', L10n.of(context).localeName), style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant)),
                  ]),
                ),
                IconButton(tooltip: hint, icon: const Icon(Icons.search_rounded), onPressed: onSearch),
              ]),
      ),
    );
  }
}

class _Filters extends StatelessWidget {
  const _Filters({required this.value, required this.onChanged});

  final LibraryFilter value;
  final ValueChanged<LibraryFilter> onChanged;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final labels = {LibraryFilter.all: l.filterAll, LibraryFilter.inProgress: l.filterInProgress, LibraryFilter.watched: l.filterWatched};
    return SizedBox(
      height: 56,
      child: ListView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
        children: [
          for (final f in LibraryFilter.values)
            Padding(
              padding: const EdgeInsetsDirectional.only(end: 8),
              child: ChoiceChip(
                label: Text(labels[f]!),
                selected: value == f,
                materialTapTargetSize: MaterialTapTargetSize.padded,
                onSelected: (_) {
                  Haptics.select();
                  onChanged(f);
                },
              ),
            ),
        ],
      ),
    );
  }
}

/// Makes a non-list child pull-to-refresh capable and centered.
class _Scrollable extends StatelessWidget {
  const _Scrollable({required this.child, required this.onRefresh});

  final Widget child;
  final Future<void> Function() onRefresh;

  @override
  Widget build(BuildContext context) => RefreshIndicator(
        onRefresh: onRefresh,
        child: LayoutBuilder(
          builder: (context, c) => SingleChildScrollView(physics: const AlwaysScrollableScrollPhysics(), child: SizedBox(height: c.maxHeight, child: child)),
        ),
      );
}

class _OfflineBanner extends StatelessWidget {
  const _OfflineBanner({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Semantics(
      liveRegion: true,
      child: DecoratedBox(
        decoration: BoxDecoration(color: t.colorScheme.secondary.withValues(alpha: 0.14), borderRadius: BorderRadius.circular(12)),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(children: [
            Icon(Icons.cloud_off_outlined, size: 20, color: t.colorScheme.secondary),
            const SizedBox(width: 12),
            Expanded(child: Text(text, style: t.textTheme.bodyMedium)),
          ]),
        ),
      ),
    );
  }
}

/// "Continue watching": the video in progress, large, with the remaining time and a resume button.
class ResumeHero extends StatelessWidget {
  const ResumeHero({super.key, required this.video, required this.onTap});

  final VideoSummary video;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final left = formatDuration(l, video.durationS * (1 - video.progress));
    return Pressable(
      radius: OlyTokens.rXl,
      onTap: onTap,
      semanticLabel: '${l.continueWatching}: ${video.title}, ${l.timeLeft(left)}',
      child: ClipRRect(
        borderRadius: BorderRadius.circular(OlyTokens.rXl),
        child: AspectRatio(
          aspectRatio: 16 / 8.5,
          child: Stack(fit: StackFit.expand, children: [
            Thumbnail(url: video.thumbnailUrl),
            const DecoratedBox(decoration: BoxDecoration(gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Color(0x00080618), Color(0x33080618), Color(0xEB080618)], stops: [0.3, 0.55, 1]))),
            PositionedDirectional(
              top: 12,
              start: 12,
              child: DecoratedBox(
                decoration: BoxDecoration(gradient: OlyTokens.cta, borderRadius: BorderRadius.circular(999)),
                child: Padding(padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4), child: Text(l.continueWatching, style: const TextStyle(color: OlyColors.onCta, fontWeight: FontWeight.w800, fontSize: 12))),
              ),
            ),
            PositionedDirectional(
              start: 16,
              end: 16,
              bottom: 14,
              child: Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                    ContentText(video.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: t.textTheme.titleMedium?.copyWith(color: Colors.white, fontWeight: FontWeight.w800, shadows: const [Shadow(blurRadius: 8)])),
                    const SizedBox(height: 4),
                    Text(l.timeLeft(left), style: const TextStyle(color: Colors.white70, fontSize: 12)),
                    const SizedBox(height: 8),
                    ClipRRect(borderRadius: BorderRadius.circular(4), child: LinearProgressIndicator(value: video.progress, minHeight: 5, backgroundColor: Colors.white24, color: OlyColors.cta)),
                  ]),
                ),
                const SizedBox(width: 14),
                Container(width: 52, height: 52, decoration: BoxDecoration(shape: BoxShape.circle, gradient: OlyTokens.brand, boxShadow: OlyTokens.glow(OlyColors.darkIndigo)), child: const Icon(Icons.play_arrow_rounded, color: Colors.white, size: 32)),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}

/// One video. [compact]: a row with a small thumbnail (phones); otherwise a vertical card (tablet, TV).
class VideoCard extends StatelessWidget {
  const VideoCard({super.key, required this.video, required this.onTap, this.selected = false, this.compact = false});

  final bool selected;
  final bool compact;
  final VideoSummary video;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final percent = (video.progress * 100).round();
    final duration = formatDuration(l, video.durationS);
    final progress = l.progressPercent(percent);
    final thumb = AspectRatio(
      aspectRatio: 16 / 9,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(compact ? 12 : 0),
        child: Stack(fit: StackFit.expand, children: [
          Hero(tag: thumbTag(video.ref), child: Thumbnail(url: video.thumbnailUrl)),
          PositionedDirectional(
            end: 6,
            bottom: video.progress > 0 ? 10 : 6,
            child: DecoratedBox(
              decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.78), borderRadius: BorderRadius.circular(6)),
              child: Padding(padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1), child: Text(formatClock(L10n.of(context), (video.durationS * 1000).round()), textDirection: TextDirection.ltr, style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w600))),
            ),
          ),
          if (video.progress > 0) Positioned(left: 0, right: 0, bottom: 0, child: LinearProgressIndicator(value: video.progress, minHeight: 4, backgroundColor: Colors.black38, color: video.watched ? const Color(0xFF6FD69A) : OlyColors.cta)),
        ]),
      ),
    );
    final info = Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.center, children: [
      ContentText(video.title, style: t.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700, height: 1.35), maxLines: 2, overflow: TextOverflow.ellipsis),
      const SizedBox(height: 4),
      Text(joinMeta([video.channel, duration]), style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant), maxLines: 1, overflow: TextOverflow.ellipsis),
      const SizedBox(height: 6),
      Wrap(spacing: 8, runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
        if (video.languages.isNotEmpty) BadgeGroup(labels: video.languages.take(3).toList()),
        if (video.watched)
          Icon(Icons.check_circle_rounded, size: 16, color: t.brightness == Brightness.dark ? const Color(0xFF6FD69A) : const Color(0xFF17763F))
        else if (video.progress > 0)
          Text(progress, style: t.textTheme.labelSmall?.copyWith(color: t.colorScheme.secondary, fontWeight: FontWeight.w700)),
      ]),
    ]);
    return Semantics(
      button: true,
      label: l.videoSemantics(video.title, duration, progress),
      excludeSemantics: true,
      child: Pressable(
        onTap: onTap,
        child: Ink(
          decoration: BoxDecoration(
            color: t.colorScheme.surface,
            borderRadius: BorderRadius.circular(OlyTokens.rLg),
            border: Border.all(color: selected ? t.colorScheme.primary : t.colorScheme.outline.withValues(alpha: 0.7), width: selected ? 2 : 1),
          ),
          child: ClipRRect(
            borderRadius: BorderRadius.circular(OlyTokens.rLg - 1),
            child: compact
                ? Padding(padding: const EdgeInsets.all(8), child: Row(children: [SizedBox(width: 136, child: thumb), const SizedBox(width: 12), Expanded(child: info)]))
                : Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [thumb, Expanded(child: Padding(padding: const EdgeInsets.all(12), child: info))]),
          ),
        ),
      ),
    );
  }
}
