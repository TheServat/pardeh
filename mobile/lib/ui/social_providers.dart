import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../data/hub_community_repository.dart';
import '../data/social_repositories.dart';
import '../domain/social.dart';
import 'providers.dart';

final communityRepositoryProvider = Provider<CommunityRepository>((ref) => HubCommunityRepository(ref.watch(apiClientProvider)));
final learnRepositoryProvider = Provider<LearnRepository>((ref) => const UnavailableLearnRepository());

/// The one copy of every post the app has seen. Feeds hold ids; cards, details and profiles read from here, so a star
/// given in one place shows everywhere. Writes are optimistic: the counter flips at once, the request follows, and a
/// failure puts the last confirmed counter back.
class PostStore extends Notifier<Map<String, CommunityPost>> {
  /// Last answer of the server per counter: what to return to when a write fails.
  final Map<String, Counter> _confirmed = {};

  /// Latest wish per counter. While a request is in flight further taps only change the wish; the loop sends the
  /// final one afterwards, so taps in a row never send out-of-order or duplicate writes.
  final Map<String, bool> _wanted = {};
  final Set<String> _busy = {};

  @override
  Map<String, CommunityPost> build() => {};

  void put(Iterable<CommunityPost> posts) {
    final next = {...state};
    for (final p in posts) {
      final old = next[p.id];
      // A richer copy (with tracks) is kept when a thinner list item arrives later.
      next[p.id] = old != null && old.tracks.isNotEmpty && p.tracks.isEmpty ? old.copyWith(stars: p.stars, saves: p.saves, comments: p.comments) : p;
    }
    state = next;
  }

  void _set(String id, {Counter? stars, Counter? saves, int? comments}) {
    final p = state[id];
    if (p == null) return;
    state = {...state, id: p.copyWith(stars: stars, saves: saves, comments: comments)};
  }

  Future<bool> toggleStar(String id) => _toggle(id, star: true);
  Future<bool> toggleSave(String id) => _toggle(id, star: false);

  Future<bool> _toggle(String id, {required bool star}) async {
    final post = state[id];
    if (post == null) return true;
    final key = '$id:${star ? 's' : 'v'}';
    final current = star ? post.stars : post.saves;
    _confirmed.putIfAbsent(key, () => current);
    final want = !current.mine;
    _wanted[key] = want;
    if (star) {
      _set(id, stars: current.toggled(want));
    } else {
      _set(id, saves: current.toggled(want));
    }
    if (_busy.contains(key)) return true;
    _busy.add(key);
    final repo = ref.read(communityRepositoryProvider);
    try {
      while (true) {
        final sent = _wanted[key]!;
        final Counter answer;
        try {
          final p = state[id];
          if (p == null) return true;
          answer = star ? await repo.setStar(p, sent) : await repo.setSave(id, sent);
        } on Object {
          if (ref.mounted) {
            final back = _confirmed[key]!;
            star ? _set(id, stars: back) : _set(id, saves: back);
          }
          return false;
        }
        if (!ref.mounted) return true;
        _confirmed[key] = answer;
        if (_wanted[key] == sent) {
          star ? _set(id, stars: answer) : _set(id, saves: answer);
          return true;
        }
      }
    } finally {
      _busy.remove(key);
      if (!_busy.contains(key)) _confirmed.remove(key);
    }
  }

  void bumpComments(String id, int by) {
    final p = state[id];
    if (p != null) _set(id, comments: p.comments + by);
  }
}

final postStoreProvider = NotifierProvider<PostStore, Map<String, CommunityPost>>(PostStore.new);

/// Contributors the app has seen, with optimistic follow.
class PeopleStore extends Notifier<Map<String, Contributor>> {
  final Map<String, bool> _wanted = {};
  final Map<String, Contributor> _confirmed = {};
  final Set<String> _busy = {};

  @override
  Map<String, Contributor> build() => {};

  void seed(Iterable<Contributor> people) {
    final next = {...state};
    for (final c in people) {
      if (c.id.isEmpty) continue;
      final old = next[c.id];
      // A full profile (with a bio) is not replaced by the short form from a feed item.
      if (old == null || (c.bio.isNotEmpty && !_busy.contains(c.id))) next[c.id] = c;
    }
    state = next;
  }

  Future<bool> toggleFollow(String id) async {
    final c = state[id];
    if (c == null) return true;
    _confirmed.putIfAbsent(id, () => c);
    final want = !c.followedByMe;
    _wanted[id] = want;
    state = {...state, id: c.copyWith(followedByMe: want, followers: (c.followers + (want ? 1 : -1)).clamp(0, 1 << 30))};
    if (_busy.contains(id)) return true;
    _busy.add(id);
    final repo = ref.read(communityRepositoryProvider);
    try {
      while (true) {
        final sent = _wanted[id]!;
        try {
          await repo.setFollow(id, sent);
        } on Object {
          if (ref.mounted) state = {...state, id: _confirmed[id]!};
          return false;
        }
        if (!ref.mounted) return true;
        final now = state[id]!;
        _confirmed[id] = now.copyWith(followedByMe: sent);
        if (_wanted[id] == sent) return true;
      }
    } finally {
      _busy.remove(id);
      _confirmed.remove(id);
    }
  }
}

final peopleStoreProvider = NotifierProvider<PeopleStore, Map<String, Contributor>>(PeopleStore.new);

class FeedState {
  const FeedState(this.ids, {this.nextCursor, this.loadingMore = false, this.loadMoreFailed = false});

  final List<String> ids;
  final String? nextCursor;
  final bool loadingMore;
  final bool loadMoreFailed;

  FeedState copyWith({List<String>? ids, String? nextCursor, bool? loadingMore, bool? loadMoreFailed, bool clearCursor = false}) =>
      FeedState(ids ?? this.ids, nextCursor: clearCursor ? null : (nextCursor ?? this.nextCursor), loadingMore: loadingMore ?? this.loadingMore, loadMoreFailed: loadMoreFailed ?? this.loadMoreFailed);
}

class FeedController extends AsyncNotifier<FeedState> {
  FeedController(this.query);

  final FeedQuery query;
  int _generation = 0;

  @override
  Future<FeedState> build() => _first();

  Future<FeedState> _first() async {
    final repo = ref.read(communityRepositoryProvider);
    final page = await repo.feed(query);
    if (!ref.mounted) return const FeedState([]);
    ref.read(postStoreProvider.notifier).put(page.posts);
    ref.read(peopleStoreProvider.notifier).seed(page.posts.map((p) => p.author));
    return FeedState([for (final p in page.posts) p.id], nextCursor: page.nextCursor);
  }

  /// Pull to refresh. A slower, older answer never overwrites a newer one.
  Future<void> refresh() async {
    final mine = ++_generation;
    try {
      final next = await _first();
      if (ref.mounted && mine == _generation) state = AsyncData(next);
    } on Object catch (e, st) {
      if (ref.mounted && mine == _generation && state.value == null) state = AsyncError(e, st);
    }
  }

  Future<void> loadMore() async {
    final cur = state.value;
    if (cur == null || cur.loadingMore || cur.nextCursor == null) return;
    final mine = _generation;
    state = AsyncData(cur.copyWith(loadingMore: true, loadMoreFailed: false));
    try {
      final page = await ref.read(communityRepositoryProvider).feed(query, cursor: cur.nextCursor);
      if (!ref.mounted || mine != _generation) return;
      ref.read(postStoreProvider.notifier).put(page.posts);
      ref.read(peopleStoreProvider.notifier).seed(page.posts.map((p) => p.author));
      final seen = {...cur.ids};
      state = AsyncData(FeedState([...cur.ids, for (final p in page.posts) if (seen.add(p.id)) p.id], nextCursor: page.nextCursor));
    } on Object {
      if (ref.mounted && mine == _generation) state = AsyncData(cur.copyWith(loadingMore: false, loadMoreFailed: true));
    }
  }
}

final communityFeedProvider = AsyncNotifierProvider.autoDispose.family<FeedController, FeedState, FeedQuery>(FeedController.new);

final topContributorsProvider = FutureProvider.autoDispose<List<Contributor>>((ref) async {
  final list = await ref.watch(communityRepositoryProvider).topContributors();
  ref.read(peopleStoreProvider.notifier).seed(list);
  return list;
});

/// One post with its tracks (a feed item can be thin). Merges into the store.
final postDetailProvider = FutureProvider.autoDispose.family<CommunityPost, String>((ref, id) async {
  final p = await ref.watch(communityRepositoryProvider).post(id);
  ref.read(postStoreProvider.notifier).put([p]);
  ref.read(peopleStoreProvider.notifier).seed([p.author]);
  return p;
});

final profileProvider = FutureProvider.autoDispose.family<Contributor, String>((ref, id) async {
  final c = await ref.watch(communityRepositoryProvider).profile(id);
  ref.read(peopleStoreProvider.notifier).seed([c]);
  return c;
});

/// Comments of one post. A new comment appears at once (pending) and is replaced by the saved one; a failed send is
/// removed and reported to the caller. The client id makes a retry land once.
class CommentsController extends AsyncNotifier<List<Comment>> {
  CommentsController(this.postId);

  final String postId;
  int _n = 0;

  @override
  Future<List<Comment>> build() => ref.read(communityRepositoryProvider).comments(postId);

  Future<bool> send(String text, Contributor me) async {
    final list = state.value ?? const [];
    final clientId = 'c-${DateTime.now().microsecondsSinceEpoch}-${_n++}';
    final pending = Comment(id: clientId, author: me, text: text, createdAt: DateTime.now(), pending: true);
    state = AsyncData([...list, pending]);
    ref.read(postStoreProvider.notifier).bumpComments(postId, 1);
    try {
      final saved = await ref.read(communityRepositoryProvider).addComment(postId, text, clientId: clientId);
      if (ref.mounted) state = AsyncData([for (final c in state.value ?? const <Comment>[]) c.id == clientId ? saved : c]);
      return true;
    } on Object {
      if (ref.mounted) {
        state = AsyncData([for (final c in state.value ?? const <Comment>[]) if (c.id != clientId) c]);
        ref.read(postStoreProvider.notifier).bumpComments(postId, -1);
      }
      return false;
    }
  }
}

final commentsProvider = AsyncNotifierProvider.autoDispose.family<CommentsController, List<Comment>, String>(CommentsController.new);

// ---- learn ----

final learnCategoriesProvider = FutureProvider.autoDispose<List<LearnCategory>>((ref) => ref.watch(learnRepositoryProvider).categories());

class RoadmapQuery {
  const RoadmapQuery({this.categoryId, this.origin, this.search = ''});

  final String? categoryId;
  final RoadmapOrigin? origin;
  final String search;

  @override
  bool operator ==(Object other) => other is RoadmapQuery && other.categoryId == categoryId && other.origin == origin && other.search == search;

  @override
  int get hashCode => Object.hash(categoryId, origin, search);
}

final roadmapsProvider = FutureProvider.autoDispose.family<List<Roadmap>, RoadmapQuery>((ref, q) => ref.watch(learnRepositoryProvider).roadmaps(categoryId: q.categoryId, origin: q.origin, query: q.search));

class RoadmapController extends AsyncNotifier<Roadmap> {
  RoadmapController(this.id);

  final String id;
  final Map<String, bool> _wanted = {};
  final Set<String> _busy = {};

  @override
  Future<Roadmap> build() => ref.read(learnRepositoryProvider).detail(id);

  /// Marks a lesson done or not. Optimistic, with the same single-flight rule as the star.
  Future<bool> setDone(String lessonId, bool done) async {
    final r = state.value;
    if (r == null) return true;
    final before = r.lessons.firstWhere((l) => l.id == lessonId).done;
    _wanted[lessonId] = done;
    void apply(bool v) => state = AsyncData(r.withLessons([for (final l in (state.value ?? r).lessons) l.id == lessonId ? l.copyWith(done: v) : l]));
    apply(done);
    if (_busy.contains(lessonId)) return true;
    _busy.add(lessonId);
    try {
      var confirmed = before;
      while (true) {
        final sent = _wanted[lessonId]!;
        try {
          await ref.read(learnRepositoryProvider).setLessonDone(id, lessonId, sent);
        } on Object {
          if (ref.mounted) apply(confirmed);
          return false;
        }
        confirmed = sent;
        if (!ref.mounted || _wanted[lessonId] == sent) return true;
      }
    } finally {
      _busy.remove(lessonId);
    }
  }
}

final roadmapProvider = AsyncNotifierProvider.autoDispose.family<RoadmapController, Roadmap, String>(RoadmapController.new);
