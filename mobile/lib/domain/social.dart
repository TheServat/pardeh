import 'package:flutter/foundation.dart';

import 'entities.dart';

/// A person who shares subtitles or roadmaps. [followedByMe] and the counts are the server's view when loaded.
@immutable
class Contributor {
  const Contributor({required this.id, required this.name, this.handle, this.avatarUrl, this.bio = '', this.followers = 0, this.shared = 0, this.followedByMe = false, this.points = 0});

  final String id;
  final String name;

  /// Public username, shown as `@handle`.
  final String? handle;
  final String? avatarUrl;
  final String bio;
  final int followers;
  final int shared;
  final bool followedByMe;
  final int points;

  Contributor copyWith({int? followers, bool? followedByMe}) => Contributor(id: id, name: name, handle: handle, avatarUrl: avatarUrl, bio: bio, followers: followers ?? this.followers, shared: shared, followedByMe: followedByMe ?? this.followedByMe, points: points);
}

/// A counter with "did I do it" (stars, saves). Optimistic updates flip [mine] and move [count] by one.
@immutable
class Counter {
  const Counter(this.count, this.mine);

  final int count;
  final bool mine;

  Counter toggled(bool on) => on == mine ? this : Counter((count + (on ? 1 : -1)).clamp(0, 1 << 30), on);

  @override
  bool operator ==(Object other) => other is Counter && other.count == count && other.mine == mine;

  @override
  int get hashCode => Object.hash(count, mine);
}

/// One subtitle track of a shared video with the quality votes of its default revision.
@immutable
class SharedTrack {
  const SharedTrack({required this.ref, required this.revisionId, this.starsAverage, this.starsCount = 0, this.author});

  final TrackRef ref;
  final String revisionId;
  final double? starsAverage;
  final int starsCount;
  final Contributor? author;
}

/// A shared video with subtitles, as a card in the community feed.
@immutable
class CommunityPost {
  const CommunityPost({
    required this.id,
    required this.title,
    required this.durationS,
    required this.languages,
    required this.author,
    required this.createdAt,
    required this.stars,
    this.youtubeId,
    this.channel,
    this.thumbnailUrl,
    this.cueEn,
    this.cueFa,
    this.comments = 0,
    this.saves = const Counter(0, false),
    this.tracks = const [],
    this.topic,
  });

  final String id;
  final String title;
  final String? channel;
  final double durationS;
  final String? youtubeId;
  final String? thumbnailUrl;
  final List<String> languages;
  final Contributor author;
  final DateTime createdAt;
  final String? cueEn;
  final String? cueFa;
  final String? topic;
  final Counter stars;
  final int comments;
  final Counter saves;
  final List<SharedTrack> tracks;

  bool get playable => youtubeId != null && tracks.isNotEmpty;

  CommunityPost copyWith({Counter? stars, Counter? saves, int? comments, Contributor? author}) => CommunityPost(
        id: id,
        title: title,
        channel: channel,
        durationS: durationS,
        youtubeId: youtubeId,
        thumbnailUrl: thumbnailUrl,
        languages: languages,
        author: author ?? this.author,
        createdAt: createdAt,
        cueEn: cueEn,
        cueFa: cueFa,
        topic: topic,
        stars: stars ?? this.stars,
        comments: comments ?? this.comments,
        saves: saves ?? this.saves,
        tracks: tracks,
      );

  /// The video as the player wants it: the community tracks as its subtitle source.
  VideoSummary toVideo() => VideoSummary(
        ref: 'yt:${youtubeId ?? id}',
        youtubeId: youtubeId ?? '',
        title: title,
        durationS: durationS,
        languages: languages,
        channel: channel,
        thumbnailUrl: thumbnailUrl,
        tracks: [for (final t in tracks) t.ref],
      );
}

@immutable
class Comment {
  const Comment({required this.id, required this.author, required this.text, required this.createdAt, this.pending = false});

  final String id;
  final Contributor author;
  final String text;
  final DateTime createdAt;

  /// True while an optimistic comment waits for the server.
  final bool pending;
}

enum FeedTab { forYou, latest, top, following }

/// What a feed shows. Equal queries share one cached feed.
@immutable
class FeedQuery {
  const FeedQuery(this.tab, {this.search = '', this.language, this.authorId});

  final FeedTab tab;
  final String search;
  final String? language;
  final String? authorId;

  @override
  bool operator ==(Object other) => other is FeedQuery && other.tab == tab && other.search == search && other.language == language && other.authorId == authorId;

  @override
  int get hashCode => Object.hash(tab, search, language, authorId);
}

@immutable
class FeedPage {
  const FeedPage(this.posts, {this.nextCursor});

  final List<CommunityPost> posts;
  final String? nextCursor;
}

/// Why a post, comment or roadmap is reported. The wire value is what the Hub accepts today (see HubCommunityRepository).
enum ReportReason { wrong, irrelevant, political, adult, spam, copyright, other }

/// What the connected Hub supports. Buttons of unsupported features are hidden, never shown dead.
@immutable
class CommunityCaps {
  const CommunityCaps({this.comments = false, this.saves = false, this.follows = false, this.profiles = false, this.stars = true, this.reports = true});

  final bool comments;
  final bool saves;
  final bool follows;
  final bool profiles;
  final bool stars;
  final bool reports;
}

// ---- learning roadmaps ----

enum RoadmapOrigin { official, community }

@immutable
class LearnCategory {
  const LearnCategory({required this.id, required this.name, this.nameFa, this.icon = 'school', this.children = const []});

  final String id;
  final String name;

  /// Persian name, when the Hub sends one.
  final String? nameFa;

  String label(bool fa) => fa ? (nameFa ?? name) : name;

  /// A short key the UI maps to an icon (code, science, design, music, business, language, school).
  final String icon;
  final List<LearnCategory> children;
}

@immutable
class Lesson {
  const Lesson({required this.id, required this.title, required this.youtubeId, required this.durationS, required this.tracks, this.done = false});

  final String id;
  final String title;
  final String youtubeId;
  final double durationS;
  final List<TrackRef> tracks;
  final bool done;

  Lesson copyWith({bool? done}) => Lesson(id: id, title: title, youtubeId: youtubeId, durationS: durationS, tracks: tracks, done: done ?? this.done);

  String get thumbnailUrl => 'https://i.ytimg.com/vi/$youtubeId/hqdefault.jpg';

  VideoSummary toVideo() => VideoSummary(ref: 'yt:$youtubeId', youtubeId: youtubeId, title: title, durationS: durationS, languages: [for (final t in tracks) t.baseLanguage], tracks: tracks, thumbnailUrl: thumbnailUrl);
}

@immutable
class Roadmap {
  const Roadmap({required this.id, required this.title, required this.description, required this.categoryId, required this.origin, required this.lessonCount, this.author, this.followers = 0, this.lessons = const [], this.doneCount = 0, this.updatedAt, this.coverYoutubeId});

  final String id;
  final String title;
  final String description;
  final String categoryId;
  final RoadmapOrigin origin;

  /// The user who made a community roadmap (null for official ones).
  final Contributor? author;
  final int lessonCount;
  final int followers;

  /// Empty in lists; filled by the detail call.
  final List<Lesson> lessons;
  final int doneCount;
  final DateTime? updatedAt;
  final String? coverYoutubeId;

  double get progress => lessonCount == 0 ? 0 : (doneCount / lessonCount).clamp(0, 1).toDouble();

  Roadmap withLessons(List<Lesson> l) => Roadmap(id: id, title: title, description: description, categoryId: categoryId, origin: origin, lessonCount: lessonCount, author: author, followers: followers, lessons: l, doneCount: l.where((e) => e.done).length, updatedAt: updatedAt, coverYoutubeId: coverYoutubeId);
}
