import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';

import '../../core/net/api_exception.dart';
import '../../domain/social.dart';
import '../l10n/app_localizations.dart';
import '../layout/adaptive.dart';
import '../social_providers.dart';
import '../theme/app_theme.dart';
import '../widgets/bidi.dart';
import '../widgets/error_text.dart';
import '../widgets/format.dart';
import '../widgets/illustrations.dart';
import '../widgets/motion.dart';
import '../widgets/oly_widgets.dart';
import '../widgets/skeleton.dart';
import '../widgets/social_widgets.dart';
import '../widgets/state_views.dart';
import '../widgets/thumbnail.dart';
import 'post_screens.dart';

/// What people share publicly: a feed of cards with tabs, search and a language filter.
class CommunityScreen extends ConsumerStatefulWidget {
  const CommunityScreen({super.key});

  @override
  ConsumerState<CommunityScreen> createState() => _CommunityScreenState();
}

class _CommunityScreenState extends ConsumerState<CommunityScreen> {
  FeedTab _tab = FeedTab.forYou;
  String? _language;
  bool _searching = false;
  String _search = '';
  final TextEditingController _query = TextEditingController();
  final FocusNode _searchFocus = FocusNode();
  final ScrollController _scroll = ScrollController();
  Timer? _debounce;

  @override
  void initState() {
    super.initState();
    _scroll.addListener(_maybeMore);
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _scroll.dispose();
    _query.dispose();
    _searchFocus.dispose();
    super.dispose();
  }

  FeedQuery get _q => FeedQuery(_tab, search: _search, language: _language);

  void _maybeMore() {
    if (_scroll.hasClients && _scroll.position.extentAfter < 600) ref.read(communityFeedProvider(_q).notifier).loadMore();
  }

  void _onSearch(String v) {
    // Typing waits a moment; each query is its own cached feed, so a late answer for an old query can never show.
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 350), () {
      if (mounted) setState(() => _search = v.trim());
    });
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final caps = ref.watch(communityRepositoryProvider).caps;
    final feed = ref.watch(communityFeedProvider(_q));
    final tabs = [(FeedTab.forYou, l.tabForYou), (FeedTab.latest, l.tabLatest), (FeedTab.top, l.tabTop), if (caps.follows) (FeedTab.following, l.tabFollowing)];
    return Scaffold(
      body: Column(children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 12, 8, 0),
            child: AnimatedSwitcher(
              duration: motion(context, const Duration(milliseconds: 240)),
              child: _searching
                  ? Row(key: const ValueKey('s'), children: [
                      Expanded(child: TextField(controller: _query, focusNode: _searchFocus, onChanged: _onSearch, textInputAction: TextInputAction.search, decoration: InputDecoration(hintText: l.searchCommunity, prefixIcon: const Icon(Icons.search_rounded)))),
                      IconButton(tooltip: l.close, icon: const Icon(Icons.close_rounded), onPressed: () => setState(() {
                            _searching = false;
                            _search = '';
                            _query.clear();
                          })),
                    ])
                  : Row(key: const ValueKey('t'), children: [
                      Expanded(child: Semantics(header: true, child: Text(l.community, style: t.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)))),
                      IconButton(
                          tooltip: l.searchCommunity,
                          icon: const Icon(Icons.search_rounded),
                          onPressed: () {
                            setState(() => _searching = true);
                            _searchFocus.requestFocus();
                          }),
                    ]),
            ),
          ),
          SizedBox(
            height: 56,
            child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6), children: [
              for (final (tab, label) in tabs)
                Padding(
                  padding: const EdgeInsetsDirectional.only(end: 8),
                  child: ChoiceChip(
                    label: Text(label),
                    selected: _tab == tab,
                    materialTapTargetSize: MaterialTapTargetSize.padded,
                    onSelected: (_) {
                      Haptics.select();
                      setState(() => _tab = tab);
                    },
                  ),
                ),
              Padding(padding: const EdgeInsets.symmetric(vertical: 8), child: VerticalDivider(width: 16, color: t.colorScheme.outline)),
              for (final (code, label) in [(null, l.filterAll), ('en', 'EN'), ('fa', 'FA')])
                Padding(
                  padding: const EdgeInsetsDirectional.only(end: 6),
                  child: ChoiceChip(
                    label: Text(label),
                    selected: _language == code,
                    materialTapTargetSize: MaterialTapTargetSize.padded,
                    onSelected: (_) {
                      Haptics.select();
                      setState(() => _language = code);
                    },
                  ),
                ),
            ]),
          ),
          Expanded(
            child: feed.when(
              loading: () => const _FeedSkeleton(),
              error: (e, _) {
                final offline = e is ApiException && e.kind == ApiErrorKind.network;
                return StateView(kind: offline ? StateKind.offline : StateKind.error, title: offline ? l.errNetwork : l.errorTitle, body: offline ? null : errorMessage(l, e), actionLabel: l.retry, onAction: () => ref.invalidate(communityFeedProvider(_q)), background: false);
              },
              data: (state) {
                final posts = ref.watch(postStoreProvider);
                final items = [for (final id in state.ids) ?posts[id]];
                return RefreshIndicator(
                  onRefresh: () async {
                    ref.invalidate(topContributorsProvider);
                    await ref.read(communityFeedProvider(_q).notifier).refresh();
                  },
                  child: items.isEmpty
                      ? ListView(children: [SizedBox(height: 420, child: StateView(kind: _tab == FeedTab.following ? StateKind.community : StateKind.noResults, title: _tab == FeedTab.following ? l.followingEmpty : l.noMatches, body: _tab == FeedTab.following ? l.followingEmptyBody : l.noMatchesBody, background: false))])
                      : LayoutBuilder(builder: (context, c) {
                          final cols = c.maxWidth >= 900 ? 2 : 1;
                          final showPeople = _tab == FeedTab.forYou && _search.isEmpty && caps.profiles;
                          return CustomScrollView(
                              controller: _scroll,
                              physics: const AlwaysScrollableScrollPhysics(),
                              slivers: [
                                if (showPeople) const SliverToBoxAdapter(child: _PeopleStrip()),
                                SliverPadding(
                                  padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
                                  sliver: cols == 1
                                      ? SliverList.separated(itemCount: items.length, separatorBuilder: (_, _) => const SizedBox(height: 14), itemBuilder: (context, i) => Reveal(index: i, child: PostCard(post: items[i], caps: caps)))
                                      : SliverMasonry(items: items, caps: caps),
                                ),
                                SliverToBoxAdapter(
                                  child: Padding(
                                    padding: const EdgeInsets.only(bottom: 32),
                                    child: Center(
                                      child: state.loadingMore
                                          ? const SizedBox(width: 26, height: 26, child: CircularProgressIndicator(strokeWidth: 3))
                                          : state.loadMoreFailed
                                              ? TextButton(onPressed: () => ref.read(communityFeedProvider(_q).notifier).loadMore(), child: Text(l.retry))
                                              : const SizedBox.shrink(),
                                    ),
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
    );
  }
}

/// Two columns of cards (wide windows).
class SliverMasonry extends StatelessWidget {
  const SliverMasonry({super.key, required this.items, required this.caps});

  final List<CommunityPost> items;
  final CommunityCaps caps;

  @override
  Widget build(BuildContext context) => SliverList.builder(
        itemCount: (items.length / 2).ceil(),
        itemBuilder: (context, row) => Padding(
          padding: const EdgeInsets.only(bottom: 14),
          child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Expanded(child: PostCard(post: items[row * 2], caps: caps)),
            const SizedBox(width: 14),
            Expanded(child: row * 2 + 1 < items.length ? PostCard(post: items[row * 2 + 1], caps: caps) : const SizedBox.shrink()),
          ]),
        ),
      );
}

class _FeedSkeleton extends StatelessWidget {
  const _FeedSkeleton();

  @override
  Widget build(BuildContext context) => ExcludeSemantics(
        child: ListView.separated(
          physics: const NeverScrollableScrollPhysics(),
          padding: const EdgeInsets.all(16),
          itemCount: 3,
          separatorBuilder: (_, _) => const SizedBox(height: 14),
          itemBuilder: (_, _) => const Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [Skeleton(width: 40, height: 40, radius: 20), SizedBox(width: 10), Skeleton(width: 140, height: 14)]),
            SizedBox(height: 10),
            AspectRatio(aspectRatio: 16 / 9, child: Skeleton(height: double.infinity, radius: 14)),
            SizedBox(height: 10),
            Skeleton(height: 14),
            SizedBox(height: 6),
            Skeleton(width: 180, height: 12),
          ]),
        ),
      );
}

/// "Top contributors": a row of avatars, like stories.
class _PeopleStrip extends ConsumerWidget {
  const _PeopleStrip();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final people = ref.watch(topContributorsProvider).value ?? const [];
    if (people.isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Padding(padding: const EdgeInsets.fromLTRB(20, 4, 20, 6), child: Text(l.topContributors, style: t.textTheme.labelLarge?.copyWith(color: t.colorScheme.onSurfaceVariant, fontWeight: FontWeight.w700))),
        SizedBox(
          // Taller with a large system font, so the avatar and its name are never clipped.
          height: 96 * MediaQuery.textScalerOf(context).scale(1).clamp(1.0, 1.6),
          child: ListView.builder(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            itemCount: people.length,
            itemBuilder: (context, i) {
              final c = people[i];
              return Semantics(
                button: true,
                label: c.name,
                excludeSemantics: true,
                child: FocusRing(
                  radius: 16,
                  child: InkWell(
                    borderRadius: BorderRadius.circular(16),
                    onTap: () => openProfile(context, c.id),
                    child: SizedBox(
                      width: 78,
                      child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                        Avatar(name: c.name, url: c.avatarUrl, size: 52, ring: i < 3),
                        const SizedBox(height: 4),
                        Padding(padding: const EdgeInsets.symmetric(horizontal: 4), child: ContentText(c.name.split(' ').first, maxLines: 1, overflow: TextOverflow.ellipsis, style: t.textTheme.labelSmall)),
                      ]),
                    ),
                  ),
                ),
              );
            },
          ),
        ),
      ]),
    );
  }
}

/// One shared video as a social card. Reads its post from the store, so a star given anywhere shows here at once.
class PostCard extends ConsumerWidget {
  const PostCard({super.key, required this.post, required this.caps});

  final CommunityPost post;
  final CommunityCaps caps;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final store = ref.read(postStoreProvider.notifier);
    final p = ref.watch(postStoreProvider.select((m) => m[post.id])) ?? post;
    final person = ref.watch(peopleStoreProvider.select((m) => m[p.author.id])) ?? p.author;
    final anonymous = person.name.isEmpty;
    void fail(String msg) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
    final open = Pressable(
      radius: OlyTokens.rLg,
      onTap: () => openPost(context, p),
      semanticLabel: '${p.title}. ${l.openPost}',
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        ClipRRect(
          borderRadius: BorderRadius.circular(OlyTokens.rLg),
          child: AspectRatio(
            aspectRatio: 16 / 9,
            child: Stack(fit: StackFit.expand, children: [
              Thumbnail(url: p.thumbnailUrl),
              const DecoratedBox(decoration: BoxDecoration(gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Color(0x00080618), Color(0x99080618)], stops: [0.5, 1]))),
              Center(child: Container(width: 52, height: 52, decoration: BoxDecoration(shape: BoxShape.circle, color: Colors.black.withValues(alpha: 0.45), border: Border.all(color: Colors.white54)), child: const Icon(Icons.play_arrow_rounded, color: Colors.white, size: 32))),
              if (p.durationS > 0)
                PositionedDirectional(end: 8, bottom: 8, child: DecoratedBox(decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.78), borderRadius: BorderRadius.circular(6)), child: Padding(padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2), child: Text(formatClock(L10n.of(context), (p.durationS * 1000).round()), textDirection: TextDirection.ltr, style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w700))))),
            ]),
          ),
        ),
        const SizedBox(height: 10),
        Padding(padding: const EdgeInsets.symmetric(horizontal: 2), child: ContentText(p.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: t.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w800, height: 1.4))),
        if (p.cueEn != null || p.cueFa != null) ...[
          const SizedBox(height: 8),
          _CuePreview(en: p.cueEn, fa: p.cueFa),
        ],
      ]),
    );
    return DecoratedBox(
      decoration: BoxDecoration(color: t.colorScheme.surface, borderRadius: BorderRadius.circular(OlyTokens.rXl - 4), border: Border.all(color: t.colorScheme.outline.withValues(alpha: 0.7))),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(10, 10, 10, 4),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Row(children: [
            Semantics(
              button: caps.profiles && !anonymous,
              label: anonymous ? l.communityMember : person.name,
              excludeSemantics: true,
              child: FocusRing(
                radius: 20,
                child: InkWell(
                  borderRadius: BorderRadius.circular(20),
                  onTap: caps.profiles && !anonymous ? () => openProfile(context, person.id) : null,
                  child: Padding(padding: const EdgeInsets.all(2), child: Avatar(name: person.name, url: person.avatarUrl, size: 40)),
                ),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                ContentText(anonymous ? l.communityMember : person.name, maxLines: 1, overflow: TextOverflow.ellipsis, style: t.textTheme.labelLarge?.copyWith(fontWeight: FontWeight.w800)),
                Text(joinMeta([if (p.createdAt.millisecondsSinceEpoch > 0) relativeTime(l, p.createdAt), p.channel]), maxLines: 1, overflow: TextOverflow.ellipsis, style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant)),
              ]),
            ),
            if (p.languages.isNotEmpty) BadgeGroup(labels: p.languages.take(3).toList()),
          ]),
          const SizedBox(height: 10),
          open,
          Row(children: [
            if (caps.stars) ReactionButton(icon: Icons.star_outline_rounded, activeIcon: Icons.star_rounded, count: p.stars.count, active: p.stars.mine, label: l.star, onTap: () async {
              Haptics.light();
              if (!await store.toggleStar(p.id) && context.mounted) fail(l.actionFailed);
            }),
            if (caps.comments) ReactionButton(icon: Icons.chat_bubble_outline_rounded, activeIcon: Icons.chat_bubble_rounded, count: p.comments, active: false, label: l.comments, onTap: () {
              Haptics.select();
              showComments(context, p.id);
            }),
            if (caps.saves) ReactionButton(icon: Icons.bookmark_border_rounded, activeIcon: Icons.bookmark_rounded, count: p.saves.count, active: p.saves.mine, activeColor: t.colorScheme.primary, label: l.save, onTap: () async {
              Haptics.light();
              if (!await store.toggleSave(p.id) && context.mounted) fail(l.actionFailed);
            }),
            const Spacer(),
            IconButton(tooltip: l.share, icon: const Icon(Icons.ios_share_rounded), onPressed: () => sharePost(p)),
          ]),
        ]),
      ),
    );
  }
}

/// Opens the Android share sheet with a link to the video and the title.
void sharePost(CommunityPost p) {
  final link = p.youtubeId != null ? 'https://www.youtube.com/watch?v=${p.youtubeId}' : 'https://pisheyar.com';
  SharePlus.instance.share(ShareParams(text: '${p.title}\n$link\n— Pisheyar', subject: p.title));
}

/// The two subtitle lines of the video as a small quote, English and Persian.
class _CuePreview extends StatelessWidget {
  const _CuePreview({this.en, this.fa});

  final String? en;
  final String? fa;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(color: t.colorScheme.surfaceContainerHighest, borderRadius: BorderRadius.circular(OlyTokens.rMd), border: BorderDirectional(start: BorderSide(color: t.colorScheme.secondary, width: 3))),
      child: Padding(
        padding: const EdgeInsets.all(10),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (en != null) SizedBox(width: double.infinity, child: ContentText(en!, maxLines: 2, overflow: TextOverflow.ellipsis, style: t.textTheme.bodySmall?.copyWith(height: 1.5))),
          if (fa != null) SizedBox(width: double.infinity, child: ContentText(fa!, maxLines: 2, overflow: TextOverflow.ellipsis, style: t.textTheme.bodySmall?.copyWith(height: 1.6, color: t.brightness == Brightness.dark ? OlyColors.cta : const Color(0xFFA34A04)))),
        ]),
      ),
    );
  }
}
