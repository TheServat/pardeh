import '../domain/social.dart';

/// The community feed and its social actions. Every write states the wanted end state ("star is on"), so repeating a
/// request, or a retry after a lost answer, is harmless (idempotent). The Hub implementation is
/// `HubCommunityRepository`; demo builds use `DemoCommunityRepository`.
abstract interface class CommunityRepository {
  CommunityCaps get caps;

  Future<FeedPage> feed(FeedQuery query, {String? cursor});
  Future<List<Contributor>> topContributors();
  Future<Contributor> profile(String id);
  Future<CommunityPost> post(String id);

  /// Sets my star on a post to [on]; returns the server's counter.
  Future<Counter> setStar(CommunityPost post, bool on);
  Future<Counter> setSave(String postId, bool on);
  Future<bool> setFollow(String userId, bool on);
  Future<List<Comment>> comments(String postId);

  /// [clientId] makes a retried send land once.
  Future<Comment> addComment(String postId, String text, {required String clientId});
  Future<void> report(String postId, ReportReason reason, {String? note});
}

/// Learning roadmaps. The Hub API for it is being built; until it exists production uses [UnavailableLearnRepository].
abstract interface class LearnRepository {
  bool get available;
  Future<List<LearnCategory>> categories();
  Future<List<Roadmap>> roadmaps({String? categoryId, RoadmapOrigin? origin, String query = ''});
  Future<List<String>> suggest(String query);
  Future<Roadmap> detail(String id);
  Future<void> setLessonDone(String roadmapId, String lessonId, bool done);
  Future<void> report(String roadmapId, ReportReason reason, {String? note});
}

class UnavailableLearnRepository implements LearnRepository {
  const UnavailableLearnRepository();

  @override
  bool get available => false;

  @override
  Future<List<LearnCategory>> categories() async => const [];
  @override
  Future<List<Roadmap>> roadmaps({String? categoryId, RoadmapOrigin? origin, String query = ''}) async => const [];
  @override
  Future<List<String>> suggest(String query) async => const [];
  @override
  Future<Roadmap> detail(String id) => Future.error(StateError('not available'));
  @override
  Future<void> setLessonDone(String roadmapId, String lessonId, bool done) async {}
  @override
  Future<void> report(String roadmapId, ReportReason reason, {String? note}) async {}
}
