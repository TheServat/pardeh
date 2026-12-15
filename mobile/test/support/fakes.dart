import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:http/http.dart' as http;
import 'package:oly_mobile/core/net/api_client.dart';
import 'package:oly_mobile/data/hub_api.dart';
import 'package:oly_mobile/ui/player/player_port.dart';

typedef FakeHandler = FutureOr<FakeResponse> Function(http.BaseRequest req);

class FakeResponse {
  FakeResponse(this.status, {this.body = '', this.headers = const {}});

  FakeResponse.json(Object json, {int status = 200}) : this(status, body: jsonEncode(json), headers: const {'content-type': 'application/json'});

  final int status;
  final String body;
  final Map<String, String> headers;
}

/// An HTTP client driven by a handler. Honours `abortTrigger` like the real one, and records every request.
class FakeHttpClient extends http.BaseClient {
  FakeHttpClient(this.handler);

  FakeHandler handler;
  final List<http.BaseRequest> requests = [];

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    requests.add(request);
    final work = Future<FakeResponse>.sync(() => handler(request));
    final FakeResponse res;
    if (request is http.Abortable && request.abortTrigger != null) {
      final aborted = request.abortTrigger!.then<FakeResponse>((_) => throw http.RequestAbortedException(request.url));
      res = await Future.any([work, aborted]);
    } else {
      res = await work;
    }
    final bytes = utf8.encode(res.body);
    return http.StreamedResponse(Stream.value(bytes), res.status, contentLength: bytes.length, headers: res.headers, request: request);
  }

  List<http.BaseRequest> to(String pathPart) => requests.where((r) => r.url.path.contains(pathPart)).toList();
}

ApiClient buildClient(
  FakeHttpClient http, {
  List<Uri>? bases,
  Future<String?> Function()? token,
  void Function()? onUnauthorized,
  Duration timeout = const Duration(seconds: 2),
}) =>
    ApiClient(
      client: http,
      bases: bases ?? [Uri.parse('https://a.test')],
      readToken: token ?? () async => 'tok',
      onUnauthorized: onUnauthorized ?? () {},
      timeout: timeout,
      sleep: (_) async {},
    );

HubApi buildApi(FakeHttpClient http, {void Function()? onUnauthorized}) => HubApi(buildClient(http, onUnauthorized: onUnauthorized));

/// A player that tests drive by hand.
class FakePlayerPort implements PlayerPort {
  FakePlayerPort({this.startMs = 0});

  final int startMs;
  final ValueNotifier<PlayerSnapshot> state = ValueNotifier(const PlayerSnapshot(ready: true));
  final List<int> seeks = [];
  int pauses = 0;
  int plays = 0;
  bool disposed = false;

  @override
  ValueListenable<PlayerSnapshot> get snapshot => state;

  void tick(int positionMs, {bool playing = true, int durationMs = 600000}) => state.value = state.value.copyWith(positionMs: positionMs, playing: playing, durationMs: durationMs);

  @override
  Widget buildView() => const ColoredBox(color: Color(0xFF000000), child: SizedBox.expand());

  @override
  Future<void> play() async {
    plays++;
    state.value = state.value.copyWith(playing: true);
  }

  @override
  Future<void> pause() async {
    pauses++;
    state.value = state.value.copyWith(playing: false);
  }

  @override
  Future<void> seekToMs(int ms) async {
    seeks.add(ms);
    state.value = state.value.copyWith(positionMs: ms);
  }

  final List<double> speeds = [];

  @override
  Future<void> setSpeed(double speed) async {
    speeds.add(speed);
    state.value = state.value.copyWith(speed: speed);
  }

  @override
  void dispose() => disposed = true;
}

/// One `GET /me/library` item as the Hub sends it (docs/hub.md "Mobile client").
Map<String, Object?> videoJson(String id, {String title = 'Video', double duration = 600, double position = 0, List<Map<String, Object?>>? tracks, bool deleted = false, int seq = 1}) => {
      'yt_id': id,
      'server_seq': seq,
      'hlc': '001765700000000.00000',
      'device_id': 'desk-1',
      'deleted': deleted,
      'updated_at': '2026-12-15T09:30:0$seq+00:00',
      'video': deleted
          ? null
          : {
              'title': title,
              'channel': 'Chan',
              'duration_s': duration,
              'thumbnail_url': 'https://i.ytimg.com/vi/$id/hqdefault.jpg',
              'languages': ['en', 'fa'],
              'active': {'fa': 'main'},
              'position_s': position,
              'watched': false,
            },
      'tracks': tracks ?? [
        {'lang': 'en', 'track_id': 'main', 'hlc': '001765700000100.00000', 'device_id': 'desk-1', 'deleted': false, 'size': 10},
        {'lang': 'fa', 'track_id': 'main', 'hlc': '001765700000200.00000', 'device_id': 'desk-1', 'deleted': false, 'size': 10},
      ],
    };

Map<String, Object?> libraryPage(List<Map<String, Object?>> items, {int cursor = 1, bool more = false, bool fullResync = false}) =>
    {'items': items, 'cursor': cursor, 'has_more': more, 'full_resync_required': fullResync};

const String ytA = 'aaaaaaaaaaa';
const String ytB = 'bbbbbbbbbbb';

const String sampleEnVtt = 'WEBVTT\n\n1\n00:00:01.000 --> 00:00:03.000\nHello brave world\n\n2\n00:00:04.000 --> 00:00:06.000\nSecond line\n';
const String sampleFaVtt = 'WEBVTT\n\n1\n00:00:01.000 --> 00:00:03.000\nسلام دنیای شجاع\n\n2\n00:00:04.000 --> 00:00:06.000\nخط دوم\n';
