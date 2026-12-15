
import '../core/config.dart';
import '../core/net/api_client.dart';
import '../core/net/api_exception.dart';
import '../core/net/cancel_token.dart';
import '../domain/entities.dart';
import '../domain/hlc.dart';
import 'hub_models.dart';

/// Result of one poll of the device login.
sealed class DevicePoll {
  const DevicePoll();
}

class DevicePending extends DevicePoll {
  const DevicePending({this.slowDown = false});
  final bool slowDown;
}

class DeviceApproved extends DevicePoll {
  const DeviceApproved(this.token);
  final String token;
}

class DeviceDenied extends DevicePoll {
  const DeviceDenied();
}

class DeviceExpired extends DevicePoll {
  const DeviceExpired();
}

/// A change pushed to `sync/push`.
class PushChange {
  const PushChange({required this.recordId, required this.hlc, required this.data});

  final String recordId;
  final String hlc;
  final Map<String, Object?> data;
}

/// Every Hub endpoint the mobile app calls, one method each. Shapes follow docs/hub.md "Mobile client" and
/// hub/openapi.yaml; see docs/mobile.md "Hub endpoints used".
class HubApi {
  HubApi(this._client);

  final ApiClient _client;

  bool _trustedVerificationUri(Uri u) =>
      (u.scheme == 'https' && AppConfig.trustedHosts.contains(u.host)) || (AppConfig.bases.length == 1 && u.host == AppConfig.bases.first.host);

  // ---- auth (device flow, RFC 8628 style) ----

  Future<DeviceCode> startDeviceLogin({required String deviceName, required String platform, CancelToken? cancel}) async {
    final res = await _client.send('POST', '/device/code', jsonBody: {'name': deviceName, 'platform': platform}, authenticated: false, retry: true, cancel: cancel);
    return parseDeviceCode(res.jsonObject(), isTrusted: _trustedVerificationUri);
  }

  /// One poll. Pending and slow-down are normal outcomes, not errors; the caller owns the loop and its cancellation.
  Future<DevicePoll> pollDeviceToken(String deviceCode, {CancelToken? cancel}) async {
    try {
      final res = await _client.send('POST', '/device/token', jsonBody: {'device_code': deviceCode}, authenticated: false, retry: false, cancel: cancel);
      if (res.status == 202) return const DevicePending();
      final token = res.jsonObject()['access_token'];
      if (token is! String || token.isEmpty) throw const ApiException(ApiErrorKind.invalid);
      return DeviceApproved(token);
    } on ApiException catch (e) {
      if (e.code == 'slow_down' || e.kind == ApiErrorKind.rateLimited) return const DevicePending(slowDown: true);
      if (e.code == 'access_denied') return const DeviceDenied();
      if (e.code == 'expired_token') return const DeviceExpired();
      rethrow;
    }
  }

  Future<AuthUser> me({CancelToken? cancel}) async => parseUser(await _client.getJson('/me', cancel: cancel));

  /// Revokes the token in use. Best effort: the caller drops the local token regardless.
  Future<void> logout({CancelToken? cancel}) async {
    await _client.send('POST', '/me/logout', retry: false, cancel: cancel);
  }

  // ---- my videos and private tracks (mobile client endpoints) ----

  /// A page of the private library changelog after [since] (a `server_seq`), tombstones included.
  Future<LibraryPage> library({required int since, CancelToken? cancel}) async =>
      parseLibraryPage(await _client.getJson('/me/library', query: {'since': '$since', 'limit': '100'}, cancel: cancel));

  /// WebVTT text of a track, size capped. Own tracks are private (library address); community tracks are public.
  Future<String> trackContent(TrackRef track, {bool quick = false, CancelToken? cancel}) async {
    final own = track.source == TrackSource.own;
    final path = own
        ? '/me/library/videos/${Uri.encodeComponent(track.ytId ?? '')}/tracks/${Uri.encodeComponent(track.language)}/${Uri.encodeComponent(track.id)}'
        : '/tracks/${Uri.encodeComponent(track.id)}/content';
    final res = await _client.send(
      'GET',
      path,
      authenticated: own,
      headers: const {'Accept': 'text/vtt'},
      maxBytes: subtitleMaxBytes,
      retry: !quick,
      timeoutOverride: quick ? const Duration(seconds: 8) : null,
      cancel: cancel,
    );
    return res.text;
  }

  /// The Hub caps a track at 3 MB inflated; a little slack for the header.
  static const int subtitleMaxBytes = 3 * 1024 * 1024 + 64 * 1024;

  // ---- community subtitles (public API, exists today) ----

  Future<int?> lookupHubVideo(String youtubeId, {CancelToken? cancel}) async {
    final res = await _client.send('POST', '/lookup', jsonBody: {'urls': ['https://www.youtube.com/watch?v=$youtubeId']}, authenticated: false, cancel: cancel);
    return parseLookupVideoId(res.jsonObject());
  }

  Future<List<TrackRef>> communityTracks(int hubVideoId, {CancelToken? cancel}) async =>
      parseCommunityTracks(await _client.getJson('/videos/$hubVideoId', authenticated: false, cancel: cancel));

  // ---- sync (positions collection) ----

  Future<SyncPullPage> syncPull(int since, {CancelToken? cancel}) async =>
      parseSyncPull(await _client.getJson('/sync/pull', query: {'since': '$since', 'limit': '200'}, cancel: cancel), Hlc.pattern);

  /// Pushes a batch. The idempotency key makes a retry of the same batch a no-op on the server.
  Future<SyncPushResult> syncPush(String deviceId, List<PushChange> changes, String idempotencyKey, {CancelToken? cancel}) async {
    final res = await _client.send(
      'POST',
      '/sync/push',
      headers: {'Idempotency-Key': idempotencyKey},
      jsonBody: {
        'device_id': deviceId,
        'changes': [
          for (final c in changes) {'collection': 'positions', 'record_id': c.recordId, 'hlc': c.hlc, 'deleted': false, 'data': c.data},
        ],
      },
      cancel: cancel,
    );
    return parseSyncPush(res.jsonObject());
  }
}

