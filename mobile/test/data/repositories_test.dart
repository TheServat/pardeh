import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:oly_mobile/core/net/api_exception.dart';
import 'package:oly_mobile/core/storage/local_store.dart';
import 'package:oly_mobile/data/position_sync.dart';
import 'package:oly_mobile/data/subtitles_repository.dart';
import 'package:oly_mobile/data/videos_repository.dart';
import 'package:oly_mobile/domain/entities.dart';
import 'package:oly_mobile/domain/hlc.dart';

import '../support/fakes.dart';

void main() {
  group('VideosRepository', () {
    test('pulls the library, validates, skips junk, builds summaries and saves the copy', () async {
      final http = FakeHttpClient((r) => FakeResponse.json(libraryPage([
            videoJson(ytA, title: 'One', position: 30, seq: 2),
            {...videoJson('short'), 'yt_id': 'short'},
            <String, Object?>{'junk': 1},
            {'yt_id': ytB},
            videoJson(ytB, title: 'Two', seq: 1),
          ], cursor: 7)));
      final store = MemoryLocalStore();
      final list = await VideosRepository(buildApi(http), store).load();
      expect(list.videos.map((v) => v.title), ['One', 'Two'], reason: 'newest first');
      final one = list.videos.first;
      expect(one.ref, 'yt:$ytA');
      expect(one.progress, closeTo(0.05, 1e-9));
      expect(one.tracks.map((t) => '${t.language}/${t.id}/${t.ytId}'), ['en/main/$ytA', 'fa/main/$ytA']);
      expect(one.tracks.first.hlc, '001765700000100.00000');
      expect(one.thumbnailUrl, 'https://i.ytimg.com/vi/$ytA/hqdefault.jpg');
      expect(list.fromCache, isFalse);
      expect(store.data.containsKey(VideosRepository.cacheKey), isTrue);
      expect(http.requests.single.url.queryParameters, {'since': '0', 'limit': '100'});
    });

    test('later pulls start from the saved cursor, apply changes and tombstones', () async {
      var call = 0;
      final http = FakeHttpClient((r) => ++call == 1
          ? FakeResponse.json(libraryPage([videoJson(ytA, title: 'A'), videoJson(ytB, title: 'B')], cursor: 5))
          : FakeResponse.json(libraryPage([videoJson(ytA, title: 'A2', seq: 6), videoJson(ytB, deleted: true, seq: 7)], cursor: 7)));
      final repo = VideosRepository(buildApi(http), MemoryLocalStore());
      await repo.load();
      final second = await repo.load();
      expect(http.requests.last.url.queryParameters['since'], '5');
      expect(second.videos.map((v) => v.title), ['A2']);
    });

    test('follows has_more across pages and never rewinds the cursor', () async {
      final http = FakeHttpClient((r) => r.url.queryParameters['since'] == '0'
          ? FakeResponse.json(libraryPage([videoJson(ytA)], cursor: 10, more: true))
          : FakeResponse.json(libraryPage([videoJson(ytB)], cursor: 4)));
      final repo = VideosRepository(buildApi(http), MemoryLocalStore());
      final list = await repo.load();
      expect(list.videos.length, 2);
      await repo.load();
      expect(http.requests.last.url.queryParameters['since'], '10');
    });

    test('full_resync_required drops the copy and pulls from zero', () async {
      var call = 0;
      final http = FakeHttpClient((r) {
        call++;
        if (call == 1) return FakeResponse.json(libraryPage([videoJson(ytA, title: 'Old')], cursor: 5));
        if (call == 2) return FakeResponse.json(libraryPage([], cursor: 0, fullResync: true));
        return FakeResponse.json(libraryPage([videoJson(ytB, title: 'Fresh')], cursor: 9));
      });
      final repo = VideosRepository(buildApi(http), MemoryLocalStore());
      await repo.load();
      final list = await repo.load();
      expect(list.videos.map((v) => v.title), ['Fresh']);
      expect(http.requests.last.url.queryParameters['since'], '0');
    });

    test('falls back to the saved copy when the network fails, flagged as cached', () async {
      final store = MemoryLocalStore();
      var online = true;
      final http = FakeHttpClient((r) => online ? FakeResponse.json(libraryPage([videoJson(ytA, title: 'Saved')])) : throw Exception('offline'));
      final repo = VideosRepository(buildApi(http), store);
      await repo.load();
      online = false;
      final offline = await repo.load();
      expect(offline.fromCache, isTrue);
      expect(offline.videos.single.title, 'Saved');
    });

    test('with nothing saved the error propagates; a 401 never uses the saved copy', () async {
      final store = MemoryLocalStore();
      final down = FakeHttpClient((r) => throw Exception('offline'));
      await expectLater(VideosRepository(buildApi(down), store).load(), throwsA(isA<ApiException>()));
      await VideosRepository(buildApi(FakeHttpClient((r) => FakeResponse.json(libraryPage([videoJson(ytA)])))), store).load();
      final unauth = FakeHttpClient((r) => FakeResponse(401));
      await expectLater(VideosRepository(buildApi(unauth), store).load(), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.unauthorized)));
    });

    test('active track wins per language, deleted tracks are ignored, foreign thumbnails are replaced', () async {
      final item = videoJson(ytA, tracks: [
        {'lang': 'fa', 'track_id': 'main', 'hlc': '001765700000100.00000', 'deleted': false},
        {'lang': 'fa', 'track_id': 'alt', 'hlc': '001765700000300.00000', 'deleted': false},
        {'lang': 'en', 'track_id': 'main', 'hlc': '001765700000100.00000', 'deleted': true},
      ]);
      (item['video']! as Map)['active'] = {'fa': 'alt'};
      (item['video']! as Map)['thumbnail_url'] = 'https://evil.example/x.jpg';
      final http = FakeHttpClient((r) => FakeResponse.json(libraryPage([item])));
      final v = (await VideosRepository(buildApi(http), MemoryLocalStore()).load()).videos.single;
      expect(v.tracks.map((t) => '${t.language}/${t.id}'), ['fa/alt']);
      expect(v.thumbnailUrl, 'https://i.ytimg.com/vi/$ytA/hqdefault.jpg');
    });

    test('a response that is not the expected shape is invalid', () async {
      final http = FakeHttpClient((r) => FakeResponse.json({'items': 'nope', 'cursor': 1}));
      await expectLater(VideosRepository(buildApi(http), MemoryLocalStore()).load(), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.invalid)));
    });
  });

  group('SubtitlesRepository', () {
    const en = TrackRef(id: 'main', language: 'en', ytId: ytA, hlc: '001765700000100.00000');
    const fa = TrackRef(id: 'main', language: 'fa', ytId: ytA, hlc: '001765700000200.00000');
    FakeHttpClient serve() => FakeHttpClient((r) => FakeResponse(200, body: r.url.path.contains('/en/') || r.url.path.contains('/tracks/e1') ? sampleEnVtt : sampleFaVtt, headers: const {'content-type': 'text/vtt'}));

    test('downloads both tracks from the library address, parses them and reuses the copy while the hlc is unchanged', () async {
      final http = serve();
      final repo = SubtitlesRepository(buildApi(http), MemoryLocalStore());
      final set = await repo.load([en, fa]);
      expect(http.requests.map((r) => r.url.path).toSet(), {'/api/v1/me/library/videos/$ytA/tracks/en/main', '/api/v1/me/library/videos/$ytA/tracks/fa/main'});
      expect(set.en.first.text, 'Hello brave world');
      expect(set.fa.first.text, 'سلام دنیای شجاع');
      final calls = http.requests.length;
      await repo.load([en, fa]);
      expect(http.requests.length, calls, reason: 'same hlc needs no request');
      await repo.load([const TrackRef(id: 'main', language: 'en', ytId: ytA, hlc: '001765700009999.00000'), fa]);
      expect(http.requests.length, calls + 1, reason: 'a newer hlc downloads that track again');
    });

    test('a changed track is kept from the old copy when the refresh fails (works offline)', () async {
      final store = MemoryLocalStore();
      var online = true;
      final http = FakeHttpClient((r) => online ? FakeResponse(200, body: sampleEnVtt) : throw Exception('offline'));
      final repo = SubtitlesRepository(buildApi(http), store);
      await repo.load([en]);
      online = false;
      final set = await repo.load([const TrackRef(id: 'main', language: 'en', ytId: ytA, hlc: '001765700009999.00000')]);
      expect(set.en.length, 2);
    });

    test('a community copy older than the freshness window is refreshed', () async {
      var now = DateTime(2026, 1, 1);
      final http = serve();
      final repo = SubtitlesRepository(buildApi(http), MemoryLocalStore(), now: () => now);
      const c = TrackRef(id: 'e1', language: 'en', source: TrackSource.community);
      await repo.load([c]);
      await repo.load([c]);
      expect(http.requests.length, 1);
      now = now.add(const Duration(days: 1));
      await repo.load([c]);
      expect(http.requests.length, 2);
    });

    test('prefers fa over fa-yt and ignores other languages', () async {
      final http = serve();
      final set = await SubtitlesRepository(buildApi(http), MemoryLocalStore()).load([const TrackRef(id: 'main', language: 'fa-yt', ytId: ytA), fa, const TrackRef(id: 'main', language: 'de', ytId: ytA)]);
      expect(http.requests.map((r) => r.url.path).toList(), ['/api/v1/me/library/videos/$ytA/tracks/fa/main']);
      expect(set.en, isEmpty);
    });

    test('community tracks use the public endpoint without the bearer token', () async {
      final http = serve();
      await SubtitlesRepository(buildApi(http), MemoryLocalStore()).load([const TrackRef(id: 'e1', language: 'en', source: TrackSource.community)]);
      expect(http.requests.single.url.path, '/api/v1/tracks/e1/content');
      expect(http.requests.single.headers.containsKey('Authorization'), isFalse);
    });

    test('an oversized subtitle file is refused', () async {
      final http = FakeHttpClient((r) => FakeResponse(200, body: 'x' * (3 * 1024 * 1024 + 100 * 1024)));
      await expectLater(SubtitlesRepository(buildApi(http), MemoryLocalStore()).load([en]), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.tooLarge)));
    });

    test('community lookup chains lookup then video tracks, and is empty when there is no match', () async {
      final http = FakeHttpClient((r) {
        if (r.url.path.endsWith('/lookup')) return FakeResponse.json({'matches': [{'video': {'id': 7}}]});
        return FakeResponse.json({'id': 7, 'tracks': [{'id': 5, 'language': 'en', 'kind': 'subtitle'}, {'id': 6, 'language': 'en', 'kind': 'summary'}]});
      });
      final tracks = await SubtitlesRepository(buildApi(http), MemoryLocalStore()).communityTracks(ytA);
      expect(tracks.map((t) => t.id), ['5']);
      expect(tracks.single.source, TrackSource.community);
      final none = FakeHttpClient((r) => FakeResponse.json({'matches': []}));
      expect(await SubtitlesRepository(buildApi(none), MemoryLocalStore()).communityTracks(ytA), isEmpty);
    });
  });

  group('PositionSync', () {
    PositionSync make(FakeHttpClient http, MemoryLocalStore store, {int now = 1700000000000}) =>
        PositionSync(api: buildApi(http), store: store, deviceId: () async => 'phone-1', nowMs: () => now);

    Map<String, Object?> pullJson(List<Map<String, Object?>> changes, {int cursor = 5, bool more = false}) =>
        {'changes': changes, 'cursor': cursor, 'has_more': more, 'full_resync_required': false};

    Map<String, Object?> change(String ref, double pos, String hlc, {String device = 'desktop-1', String rid = 'r1', bool deleted = false}) => {
          'collection': 'positions', 'record_id': rid, 'hlc': hlc, 'device_id': device, 'deleted': deleted, 'server_seq': 1,
          'data': deleted ? null : {'video_ref': ref, 'position_s': pos, 'watched': false, 'duration_s': 600},
        };

    test('pull merges positions from the desktop, ignores other collections and tombstones, and advances the cursor', () async {
      final http = FakeHttpClient((r) => FakeResponse.json(pullJson([
            change('yt:$ytA', 123.5, Hlc.format(1700000000000)),
            {'collection': 'notes', 'record_id': 'n', 'hlc': Hlc.format(1), 'device_id': 'd', 'deleted': false, 'data': {'text': 'x'}},
            change('yt:$ytB', 0, Hlc.format(1700000000001), rid: 'r2', deleted: true),
          ])));
      final sync = make(http, MemoryLocalStore());
      await sync.sync();
      expect(sync.positionFor('yt:$ytA')!.positionS, 123.5);
      expect(sync.positionFor('yt:$ytB'), isNull);
      expect(http.to('push'), isEmpty, reason: 'nothing dirty');
    });

    test('a local save is pushed once with an idempotency key and a valid record, then no longer dirty', () async {
      late Map<String, dynamic> sent;
      final http = FakeHttpClient((r) async {
        if (r.url.path.endsWith('/pull')) return FakeResponse.json(pullJson([]));
        sent = jsonDecode((r as dynamic).body as String) as Map<String, dynamic>;
        final rid = (sent['changes'] as List).first['record_id'];
        return FakeResponse.json({'accepted': [{'collection': 'positions', 'record_id': rid, 'server_seq': 9}], 'rejected': [], 'cursor': 9});
      });
      final sync = make(http, MemoryLocalStore());
      await sync.save(videoRef: 'yt:$ytA', positionS: 42, watched: false, durationS: 600);
      await sync.sync();
      final change0 = (sent['changes'] as List).first as Map<String, dynamic>;
      expect(sent['device_id'], 'phone-1');
      expect(change0['collection'], 'positions');
      expect(change0['data'], {'video_ref': 'yt:$ytA', 'position_s': 42.0, 'watched': false, 'duration_s': 600.0});
      expect(Hlc.isValid(change0['hlc'] as String), isTrue);
      expect(http.to('push').single.headers['Idempotency-Key'], isNotEmpty);
      expect(sync.positionFor('yt:$ytA')!.dirty, isFalse);
      await sync.sync();
      expect(http.to('push').length, 1, reason: 'a clean book pushes nothing');
    });

    test('a failed push stays dirty and the retry reuses the same idempotency key', () async {
      var fail = true;
      final http = FakeHttpClient((r) async {
        if (r.url.path.endsWith('/pull')) return FakeResponse.json(pullJson([]));
        if (fail) return FakeResponse(500);
        final rid = (jsonDecode((r as dynamic).body as String)['changes'] as List).first['record_id'];
        return FakeResponse.json({'accepted': [{'collection': 'positions', 'record_id': rid, 'server_seq': 1}], 'rejected': [], 'cursor': 1});
      });
      final sync = make(http, MemoryLocalStore());
      await sync.save(videoRef: 'yt:$ytA', positionS: 1, watched: false);
      await expectLater(sync.sync(), throwsA(isA<ApiException>()));
      expect(sync.positionFor('yt:$ytA')!.dirty, isTrue);
      fail = false;
      await sync.sync();
      final keys = http.to('push').map((r) => r.headers['Idempotency-Key']).toSet();
      expect(keys.length, 1);
      expect(sync.positionFor('yt:$ytA')!.dirty, isFalse);
    });

    test('concurrent sync calls share one run (single-flight)', () async {
      final http = FakeHttpClient((r) => FakeResponse.json(pullJson([])));
      final sync = make(http, MemoryLocalStore());
      await Future.wait([sync.sync(), sync.sync(), sync.sync()]);
      expect(http.to('pull').length, 1);
    });

    test('a stale rejection stops retrying that stamp; the newer remote value wins on the next pull', () async {
      final http = FakeHttpClient((r) async {
        if (r.url.path.endsWith('/pull')) return FakeResponse.json(pullJson([change('yt:$ytA', 500, Hlc.format(1700000000000 + 999999), rid: 'r9')]));
        return FakeResponse.json({'accepted': [], 'rejected': [{'collection': 'positions', 'record_id': 'r9', 'reason': 'stale'}], 'cursor': 3});
      });
      final sync = make(http, MemoryLocalStore());
      await sync.save(videoRef: 'yt:$ytA', positionS: 1, watched: false);
      await sync.sync();
      expect(sync.positionFor('yt:$ytA')!.positionS, 500);
    });

    test('the book survives a restart', () async {
      final store = MemoryLocalStore();
      final http = FakeHttpClient((r) => FakeResponse.json(pullJson([])));
      await make(http, store).save(videoRef: 'yt:$ytA', positionS: 77, watched: false);
      final again = make(http, store);
      await again.load();
      expect(again.positionFor('yt:$ytA')!.positionS, 77);
      expect(again.positionFor('yt:$ytA')!.dirty, isTrue);
    });
  });
}
