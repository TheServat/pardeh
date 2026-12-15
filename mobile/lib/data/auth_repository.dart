import 'dart:async';

import 'package:uuid/uuid.dart';

import '../core/net/api_exception.dart';
import '../core/net/cancel_token.dart';
import '../core/storage/local_store.dart';
import '../core/storage/token_store.dart';
import '../domain/entities.dart';
import '../core/net/api_client.dart' show Sleeper;
import 'hub_api.dart';

/// Outcome of a finished device login.
enum LoginOutcome { approved, denied, expired }

/// Token lifecycle: device login, session restore, sign-out. The token is only ever read from and written to the
/// secure [TokenStore].
class AuthRepository {
  AuthRepository(this._api, this._tokens, this._store, {Sleeper? sleep}) : _sleep = sleep ?? ((d) => Future<void>.delayed(d));

  final HubApi _api;
  final TokenStore _tokens;
  final LocalStore _store;
  final Future<void> Function(Duration) _sleep;

  Future<bool> hasToken() async => (await _tokens.readToken())?.isNotEmpty ?? false;

  /// The stable sync device id of this install, created on first use.
  Future<String> deviceId() async {
    final existing = await _tokens.readDeviceId();
    if (existing != null && existing.isNotEmpty) return existing;
    final id = 'android-${const Uuid().v4().replaceAll('-', '').substring(0, 16)}';
    await _tokens.writeDeviceId(id);
    return id;
  }

  Future<DeviceCode> startLogin(String platform, {CancelToken? cancel}) =>
      _api.startDeviceLogin(deviceName: 'Pisheyar mobile', platform: platform, cancel: cancel);

  /// Polls until the user decides, the code expires or [cancel] fires. On approval the token is stored before returning.
  Future<LoginOutcome> awaitApproval(DeviceCode code, {required CancelToken cancel, DateTime Function()? now}) async {
    final clock = now ?? DateTime.now;
    final deadline = clock().add(code.expiresIn);
    var interval = code.interval;
    while (clock().isBefore(deadline)) {
      await Future.any([_sleep(interval), cancel.whenCancelled]);
      if (cancel.isCancelled) throw const ApiException(ApiErrorKind.cancelled);
      try {
        switch (await _api.pollDeviceToken(code.deviceCode, cancel: cancel)) {
          case DeviceApproved(:final token):
            await _tokens.writeToken(token);
            return LoginOutcome.approved;
          case DeviceDenied():
            return LoginOutcome.denied;
          case DeviceExpired():
            return LoginOutcome.expired;
          case DevicePending(:final slowDown):
            if (slowDown) interval += const Duration(seconds: 5);
        }
      } on ApiException catch (e) {
        // A flaky network while waiting for the user is expected; keep polling until the code expires.
        if (!e.isTransient) rethrow;
      }
    }
    return LoginOutcome.expired;
  }

  /// The signed-in user; throws [ApiException] (unauthorized when the token is no longer valid).
  Future<AuthUser> currentUser({CancelToken? cancel}) => _api.me(cancel: cancel);

  /// Revokes the token on the server (best effort), then forgets it and per-account cached data.
  Future<void> signOut() async {
    try {
      await _api.logout();
    } on ApiException {
      // Offline or already invalid: the local sign-out must still happen.
    }
    await clearLocalSession();
  }

  /// Local part of sign-out, also used when the server answers 401.
  Future<void> clearLocalSession() async {
    await _tokens.clearToken();
    await _store.deletePrefix('acct:');
  }
}
