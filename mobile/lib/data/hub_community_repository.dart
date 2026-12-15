import '../core/net/api_client.dart';
import '../domain/entities.dart';
import '../domain/social.dart';
import 'social_repositories.dart';

/// Community feed on the Hub's public API as it exists today: `/latest`, `/trending`, `/search`, `/leaderboard`,
/// `/videos/{id}`, `/tracks/{id}`, `/revisions/{id}/votes` and `/reports`. Features that need the social API
/// (profiles, follows, comments, saves, likes with removal) are reported through [caps] and hidden in the UI.
///
/// Gaps this class works around, to be closed on the Hub (see the final report of the redesign):
///  - video items carry no author, no YouTube id and no cue preview (a `youtube_id` or `url` field is read when present);
///  - a star cannot be removed (no DELETE on votes);
///  - the report reasons wrong/poor, irrelevant, political, adult are folded into the five the Hub knows; the exact reason
///    is kept as a `[reason]` prefix of the note.
class HubCommunityRepository implements CommunityRepository {
  HubCommunityRepository(this._client);

  final ApiClient _client;

  @override
  CommunityCaps get caps => const CommunityCaps();

  static const Contributor _anonymous = Contributor(id: '', name: '');

  Map<String, dynamic> _map(Object? o) => o is Map<String, dynamic> ? o : const {};

  String? _ytId(Map<String, dynamic> v) {
    final direct = v['youtube_id'] ?? v['yt_id'];
    if (direct is String && direct.isNotEmpty) return direct;
    final url = v['url'] ?? v['source_url'];
    if (url is String) {
      final uri = Uri.tryParse(url);
      final id = uri?.queryParameters['v'] ?? (uri?.host == 'youtu.be' && uri!.pathSegments.isNotEmpty ? uri.pathSegments.first : null);
      if (id != null && id.length == 11) return id;
    }
    return null;
  }

  CommunityPost _post(Map<String, dynamic> v, {String? title, String? language, Map<String, dynamic>? moment}) {
    final id = '${v['id'] ?? v['video_id']}';
    final yt = _ytId(v);
    final lang = language ?? v['language'];
    final text = moment?['text'];
    return CommunityPost(
      id: id,
      title: '${title ?? v['title'] ?? ''}',
      channel: v['channel'] as String?,
      durationS: (v['duration_s'] as num?)?.toDouble() ?? 0,
      youtubeId: yt,
      thumbnailUrl: yt == null ? null : 'https://i.ytimg.com/vi/$yt/hqdefault.jpg',
      languages: [if (lang is String && lang.isNotEmpty) lang],
      author: _anonymous,
      createdAt: DateTime.tryParse('${v['created_at']}') ?? DateTime.fromMillisecondsSinceEpoch(0),
      stars: const Counter(0, false),
      cueEn: text is String && lang != 'fa' ? text : null,
      cueFa: text is String && lang == 'fa' ? text : null,
    );
  }

  @override
  Future<FeedPage> feed(FeedQuery q, {String? cursor}) async {
    if (q.tab == FeedTab.following) return const FeedPage([]);
    final query = <String, String>{'limit': '20', 'cursor': ?cursor, if (q.language != null) 'language': q.language!};
    if (q.search.trim().isNotEmpty) {
      final j = await _client.getJson('/search', query: {...query, 'q': q.search.trim(), 'sort': q.tab == FeedTab.latest ? 'latest' : (q.tab == FeedTab.top ? 'top' : 'relevance')}, authenticated: false);
      final results = j['results'];
      return FeedPage([
        if (results is List)
          for (final r in results)
            if (r is Map<String, dynamic>) _post({...r, 'id': r['video_id']}, moment: r['moment'] is Map<String, dynamic> ? r['moment'] as Map<String, dynamic> : null),
      ], nextCursor: j['next_cursor'] as String?);
    }
    final j = await _client.getJson(q.tab == FeedTab.latest ? '/latest' : '/trending', query: query, authenticated: false);
    final items = j['items'];
    return FeedPage([if (items is List) for (final v in items) if (v is Map<String, dynamic>) _post(v)], nextCursor: j['next_cursor'] as String?);
  }

  @override
  Future<List<Contributor>> topContributors() async {
    final j = await _client.getJson('/leaderboard', query: {'period': 'all'}, authenticated: false);
    final items = j['items'];
    return [
      if (items is List)
        for (final u in items)
          if (u is Map<String, dynamic>) Contributor(id: '${u['user_id']}', name: '${u['name']}', points: (u['points'] as num?)?.toInt() ?? 0),
    ];
  }

  @override
  Future<CommunityPost> post(String id) async {
    final v = _map(await _client.getJson('/videos/$id', authenticated: false));
    final tracks = <SharedTrack>[];
    var starsTotal = 0;
    for (final t in (v['tracks'] is List ? v['tracks'] as List : const [])) {
      final m = _map(t);
      if (m['kind'] != 'subtitle' || m['default_revision_id'] == null) continue;
      final detail = _map(await _client.getJson('/tracks/${m['id']}', authenticated: false));
      final revs = detail['revisions'] is List ? detail['revisions'] as List : const [];
      final def = revs.map(_map).where((r) => r['id'] == m['default_revision_id']).firstOrNull ?? const <String, dynamic>{};
      final author = _map(def['author']);
      starsTotal += (def['stars_count'] as num?)?.toInt() ?? 0;
      tracks.add(SharedTrack(
        ref: TrackRef(id: '${m['id']}', language: '${m['language']}', source: TrackSource.community),
        revisionId: '${m['default_revision_id']}',
        starsAverage: (def['stars_average'] as num?)?.toDouble(),
        starsCount: (def['stars_count'] as num?)?.toInt() ?? 0,
        author: author['id'] == null ? null : Contributor(id: '${author['id']}', name: '${author['name']}'),
      ));
    }
    final base = _post(v);
    return CommunityPost(
      id: base.id,
      title: base.title,
      channel: base.channel,
      durationS: base.durationS,
      youtubeId: base.youtubeId,
      thumbnailUrl: base.thumbnailUrl,
      languages: [for (final t in tracks) t.ref.baseLanguage],
      author: tracks.map((t) => t.author).whereType<Contributor>().firstOrNull ?? _anonymous,
      createdAt: base.createdAt,
      stars: Counter(starsTotal, false),
      tracks: tracks,
    );
  }

  @override
  Future<Counter> setStar(CommunityPost post, bool on) async {
    if (!on) throw UnsupportedError('A star cannot be removed on this Hub yet.');
    final full = post.tracks.isEmpty ? await this.post(post.id) : post;
    if (full.tracks.isEmpty) throw StateError('no track');
    final track = full.tracks.firstWhere((t) => t.ref.baseLanguage == 'fa', orElse: () => full.tracks.first);
    // One vote per user per revision: voting again just updates it, so a retry is harmless.
    await _client.send('POST', '/revisions/${track.revisionId}/votes', jsonBody: {'stars': 5});
    return Counter(full.stars.count + (post.stars.mine ? 0 : 1), true);
  }

  @override
  Future<void> report(String postId, ReportReason reason, {String? note}) async {
    final wire = switch (reason) {
      ReportReason.wrong => 'wrong',
      ReportReason.spam => 'spam',
      ReportReason.copyright => 'copyright',
      ReportReason.adult => 'offensive',
      ReportReason.irrelevant || ReportReason.political || ReportReason.other => 'other',
    };
    final text = '[${reason.name}] ${note ?? ''}'.trim();
    await _client.send('POST', '/reports', jsonBody: {'video_id': int.tryParse(postId), 'reason': wire, if (text.length > 3) 'note': text.length > 500 ? text.substring(0, 500) : text}, retry: false);
  }

  Never _no() => throw UnsupportedError('Not available on this Hub yet.');

  @override
  Future<Contributor> profile(String id) async => _no();
  @override
  Future<Counter> setSave(String postId, bool on) async => _no();
  @override
  Future<bool> setFollow(String userId, bool on) async => _no();
  @override
  Future<List<Comment>> comments(String postId) async => _no();
  @override
  Future<Comment> addComment(String postId, String text, {required String clientId}) async => _no();
}
