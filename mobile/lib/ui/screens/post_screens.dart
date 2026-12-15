import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../domain/social.dart';
import '../auth_controller.dart';
import '../l10n/app_localizations.dart';
import '../social_providers.dart';
import '../theme/app_theme.dart';
import '../widgets/bidi.dart';
import '../widgets/format.dart';
import '../widgets/illustrations.dart';
import '../widgets/motion.dart';
import '../widgets/oly_widgets.dart';
import '../widgets/report_sheet.dart';
import '../widgets/social_widgets.dart';
import '../widgets/state_views.dart';
import '../widgets/thumbnail.dart';
import 'community_screen.dart';
import 'player_screen.dart';

void openPost(BuildContext context, CommunityPost p) => Navigator.of(context).push(appRoute<void>(context, (_) => PostDetailScreen(postId: p.id)));
void openProfile(BuildContext context, String id) => Navigator.of(context).push(appRoute<void>(context, (_) => ProfileScreen(userId: id)));

void showComments(BuildContext context, String postId) => showOlySheet<void>(context, (_) => FractionallySizedBox(heightFactor: 0.8, child: _CommentsBody(postId: postId)), scroll: false);

/// A shared video: preview, who made it, the tracks with their stars, comments, and the actions.
class PostDetailScreen extends ConsumerWidget {
  const PostDetailScreen({super.key, required this.postId});

  final String postId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final caps = ref.watch(communityRepositoryProvider).caps;
    final detail = ref.watch(postDetailProvider(postId));
    final p = ref.watch(postStoreProvider.select((m) => m[postId]));
    final store = ref.read(postStoreProvider.notifier);
    if (p == null) {
      return Scaffold(appBar: AppBar(), body: detail.when(loading: () => const Center(child: CircularProgressIndicator()), error: (_, _) => StateView(kind: StateKind.error, title: l.errorTitle, actionLabel: l.retry, onAction: () => ref.invalidate(postDetailProvider(postId))), data: (_) => const SizedBox.shrink()));
    }
    final person = ref.watch(peopleStoreProvider.select((m) => m[p.author.id])) ?? p.author;
    final anonymous = person.name.isEmpty;
    void fail() => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(l.actionFailed)));
    return Scaffold(
      appBar: AppBar(
        title: Text(l.community),
        actions: [
          IconButton(tooltip: l.share, icon: const Icon(Icons.ios_share_rounded), onPressed: () => sharePost(p)),
          if (caps.reports) IconButton(tooltip: l.report, icon: const Icon(Icons.flag_outlined), onPressed: () => showReportSheet(context, onSubmit: (r, n) => ref.read(communityRepositoryProvider).report(p.id, r, note: n))),
        ],
      ),
      body: Align(
        alignment: Alignment.topCenter,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 720),
          child: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 32), children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(OlyTokens.rXl),
              child: AspectRatio(
                aspectRatio: 16 / 9,
                child: Stack(fit: StackFit.expand, children: [
                  Thumbnail(url: p.thumbnailUrl),
                  const DecoratedBox(decoration: BoxDecoration(gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Color(0x00080618), Color(0xB3080618)], stops: [0.5, 1]))),
                  if (p.durationS > 0) PositionedDirectional(end: 10, bottom: 10, child: DecoratedBox(decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.78), borderRadius: BorderRadius.circular(6)), child: Padding(padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2), child: Text(formatClock(L10n.of(context), (p.durationS * 1000).round()), textDirection: TextDirection.ltr, style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w700))))),
                ]),
              ),
            ),
            const SizedBox(height: 14),
            ContentText(p.title, style: t.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w800, height: 1.4)),
            const SizedBox(height: 10),
            Row(children: [
              Avatar(name: person.name, url: person.avatarUrl, size: 44),
              const SizedBox(width: 10),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  ContentText(anonymous ? l.communityMember : person.name, style: t.textTheme.labelLarge?.copyWith(fontWeight: FontWeight.w800)),
                  Text(joinMeta([if (p.createdAt.millisecondsSinceEpoch > 0) relativeTime(l, p.createdAt), p.channel]), style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant)),
                ]),
              ),
              if (caps.follows && !anonymous) _FollowButton(userId: person.id, following: person.followedByMe),
            ]),
            if (p.cueEn != null || p.cueFa != null) ...[const SizedBox(height: 14), _Quote(en: p.cueEn, fa: p.cueFa)],
            const SizedBox(height: 14),
            Row(children: [
              if (caps.stars) ReactionButton(icon: Icons.star_outline_rounded, activeIcon: Icons.star_rounded, count: p.stars.count, active: p.stars.mine, label: l.star, onTap: () async {
                Haptics.light();
                if (!await store.toggleStar(p.id) && context.mounted) fail();
              }),
              if (caps.comments) ReactionButton(icon: Icons.chat_bubble_outline_rounded, activeIcon: Icons.chat_bubble_rounded, count: p.comments, active: false, label: l.comments, onTap: () => showComments(context, p.id)),
              if (caps.saves) ReactionButton(icon: Icons.bookmark_border_rounded, activeIcon: Icons.bookmark_rounded, count: p.saves.count, active: p.saves.mine, activeColor: t.colorScheme.primary, label: l.save, onTap: () async {
                Haptics.light();
                if (!await store.toggleSave(p.id) && context.mounted) fail();
              }),
            ]),
            const SizedBox(height: 10),
            detail.when(
              loading: () => const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator())),
              error: (_, _) => TextButton(onPressed: () => ref.invalidate(postDetailProvider(postId)), child: Text(l.retry)),
              data: (full) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                FilledButton.icon(
                  onPressed: full.playable ? () => Navigator.of(context).push(appRoute<void>(context, (_) => PlayerScreen(video: full.toVideo()))) : null,
                  icon: const Icon(Icons.play_arrow_rounded),
                  label: Text(l.playWithSubtitles),
                ),
                if (!full.playable) Padding(padding: const EdgeInsets.only(top: 6), child: Text(l.cannotPlayShared, style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant))),
                const SizedBox(height: 18),
                Text(l.subtitleTracks, style: t.textTheme.labelLarge?.copyWith(color: t.colorScheme.onSurfaceVariant, fontWeight: FontWeight.w700)),
                const SizedBox(height: 8),
                for (final tr in full.tracks) _TrackTile(track: tr),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}

class _Quote extends StatelessWidget {
  const _Quote({this.en, this.fa});

  final String? en;
  final String? fa;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(color: t.colorScheme.surfaceContainerHighest, borderRadius: BorderRadius.circular(OlyTokens.rMd), border: BorderDirectional(start: BorderSide(color: t.colorScheme.secondary, width: 3))),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (en != null) SizedBox(width: double.infinity, child: ContentText(en!, style: t.textTheme.bodyMedium?.copyWith(height: 1.6))),
          if (fa != null) SizedBox(width: double.infinity, child: ContentText(fa!, style: t.textTheme.bodyMedium?.copyWith(height: 1.7, color: t.brightness == Brightness.dark ? OlyColors.cta : const Color(0xFFA34A04)))),
        ]),
      ),
    );
  }
}

class _TrackTile extends StatelessWidget {
  const _TrackTile({required this.track});

  final SharedTrack track;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: t.colorScheme.surface, borderRadius: BorderRadius.circular(OlyTokens.rMd), border: Border.all(color: t.colorScheme.outline.withValues(alpha: 0.7))),
      child: Row(children: [
        BadgeGroup(labels: [track.ref.language]),
        const SizedBox(width: 10),
        Expanded(child: ContentText(track.author?.name ?? l.communityMember, style: t.textTheme.bodyMedium, maxLines: 1, overflow: TextOverflow.ellipsis)),
        if (track.starsAverage != null) ...[Icon(Icons.star_rounded, size: 18, color: t.colorScheme.secondary), const SizedBox(width: 3), Text(localizeDigits('${track.starsAverage!.toStringAsFixed(1)} (${track.starsCount})', l.localeName), style: t.textTheme.labelMedium, textDirection: TextDirection.ltr)],
      ]),
    );
  }
}

class _FollowButton extends ConsumerWidget {
  const _FollowButton({required this.userId, required this.following});

  final String userId;
  final bool following;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    Future<void> tap() async {
      Haptics.medium();
      final ok = await ref.read(peopleStoreProvider.notifier).toggleFollow(userId);
      if (!ok && context.mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(l.actionFailed)));
    }

    return AnimatedSwitcher(
      duration: motion(context, const Duration(milliseconds: 260)),
      switchInCurve: OlyCurves.spring,
      child: following
          ? OutlinedButton.icon(key: const ValueKey('on'), onPressed: tap, icon: const Icon(Icons.check_rounded, size: 18), label: Text(l.following))
          : FilledButton.icon(key: const ValueKey('off'), onPressed: tap, style: FilledButton.styleFrom(backgroundColor: t.colorScheme.primary, foregroundColor: t.colorScheme.onPrimary), icon: const Icon(Icons.person_add_alt_1_rounded, size: 18), label: Text(l.follow)),
    );
  }
}

/// A contributor: avatar, bio, counts, follow, and what they shared.
class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key, required this.userId});

  final String userId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final caps = ref.watch(communityRepositoryProvider).caps;
    final profile = ref.watch(profileProvider(userId));
    final c = ref.watch(peopleStoreProvider.select((m) => m[userId]));
    final feed = ref.watch(communityFeedProvider(FeedQuery(FeedTab.latest, authorId: userId)));
    final posts = ref.watch(postStoreProvider);
    return Scaffold(
      appBar: AppBar(title: Text(c?.handle != null ? '@${c!.handle}' : l.community)),
      body: c == null
          ? profile.when(loading: () => const Center(child: CircularProgressIndicator()), error: (_, _) => StateView(kind: StateKind.error, title: l.errorTitle, actionLabel: l.retry, onAction: () => ref.invalidate(profileProvider(userId)), background: false), data: (_) => const SizedBox.shrink())
          : Align(
              alignment: Alignment.topCenter,
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 720),
                child: ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 32), children: [
                  Reveal(
                    child: Column(children: [
                      Avatar(name: c.name, url: c.avatarUrl, size: 96, ring: true),
                      const SizedBox(height: 12),
                      ContentText(c.name, style: t.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w800)),
                      if (c.bio.isNotEmpty) Padding(padding: const EdgeInsets.fromLTRB(24, 6, 24, 0), child: ContentText(c.bio, textAlign: TextAlign.center, style: t.textTheme.bodyMedium?.copyWith(color: t.colorScheme.onSurfaceVariant, height: 1.7))),
                      const SizedBox(height: 14),
                      Row(mainAxisAlignment: MainAxisAlignment.center, children: [_Stat(value: compactCount(L10n.of(context), c.followers), label: l.followers), const SizedBox(width: 28), _Stat(value: compactCount(L10n.of(context), c.shared), label: l.sharedItems), const SizedBox(width: 28), _Stat(value: compactCount(L10n.of(context), c.points), label: l.points)]),
                      const SizedBox(height: 14),
                      if (caps.follows) _FollowButton(userId: c.id, following: c.followedByMe),
                    ]),
                  ),
                  const SizedBox(height: 22),
                  Text(l.sharedItems, style: t.textTheme.labelLarge?.copyWith(color: t.colorScheme.onSurfaceVariant, fontWeight: FontWeight.w700)),
                  const SizedBox(height: 8),
                  feed.when(
                    loading: () => const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator())),
                    error: (_, _) => TextButton(onPressed: () => ref.invalidate(communityFeedProvider(FeedQuery(FeedTab.latest, authorId: userId))), child: Text(l.retry)),
                    data: (s) => Column(children: [for (final (i, id) in s.ids.indexed) if (posts[id] != null) Padding(padding: const EdgeInsets.only(bottom: 14), child: Reveal(index: i, child: PostCard(post: posts[id]!, caps: caps)))]),
                  ),
                ]),
              ),
            ),
    );
  }
}

class _Stat extends StatelessWidget {
  const _Stat({required this.value, required this.label});

  final String value;
  final String label;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Column(children: [Text(value, style: t.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800)), Text(label, style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant))]);
  }
}

class _CommentsBody extends ConsumerStatefulWidget {
  const _CommentsBody({required this.postId});

  final String postId;

  @override
  ConsumerState<_CommentsBody> createState() => _CommentsBodyState();
}

class _CommentsBodyState extends ConsumerState<_CommentsBody> {
  final TextEditingController _text = TextEditingController();
  bool _sending = false;

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final body = _text.text.trim();
    if (body.isEmpty || _sending) return;
    final user = ref.read(authControllerProvider).user;
    final me = Contributor(id: 'me', name: user?.name ?? '');
    setState(() => _sending = true);
    _text.clear();
    Haptics.light();
    final ok = await ref.read(commentsProvider(widget.postId).notifier).send(body, me);
    if (!mounted) return;
    setState(() => _sending = false);
    if (!ok) {
      _text.text = body; // keep what was typed so it can be sent again
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(L10n.of(context).actionFailed)));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final t = Theme.of(context);
    final comments = ref.watch(commentsProvider(widget.postId));
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: Column(children: [
        Padding(padding: const EdgeInsets.fromLTRB(20, 0, 20, 8), child: Row(children: [Text(l.comments, style: t.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800))])),
        Expanded(
          child: comments.when(
            loading: () => const Center(child: CircularProgressIndicator()),
            error: (_, _) => Center(child: TextButton(onPressed: () => ref.invalidate(commentsProvider(widget.postId)), child: Text(l.retry))),
            data: (list) => list.isEmpty
                ? Center(child: Text(l.noComments, style: t.textTheme.bodyMedium?.copyWith(color: t.colorScheme.onSurfaceVariant)))
                : ListView.builder(
                    padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                    itemCount: list.length,
                    itemBuilder: (context, i) {
                      final c = list[i];
                      return AnimatedOpacity(
                        opacity: c.pending ? 0.55 : 1,
                        duration: motion(context, const Duration(milliseconds: 200)),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(vertical: 8),
                          child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                            Avatar(name: c.author.name, url: c.author.avatarUrl, size: 34),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                                Text(joinMeta([c.author.name.isEmpty ? l.communityMember : c.author.name, relativeTime(l, c.createdAt)]), style: t.textTheme.labelMedium?.copyWith(color: t.colorScheme.onSurfaceVariant)),
                                const SizedBox(height: 2),
                                ContentText(c.text, style: t.textTheme.bodyMedium?.copyWith(height: 1.6)),
                              ]),
                            ),
                          ]),
                        ),
                      );
                    },
                  ),
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 8, 12),
          child: Row(children: [
            Expanded(child: TextField(controller: _text, maxLength: 500, buildCounter: (_, {required currentLength, required isFocused, maxLength}) => null, textInputAction: TextInputAction.send, onSubmitted: (_) => _send(), decoration: InputDecoration(hintText: l.addComment))),
            IconButton.filled(tooltip: l.send, onPressed: _sending ? null : _send, icon: const Icon(Icons.send_rounded)),
          ]),
        ),
      ]),
    );
  }
}
