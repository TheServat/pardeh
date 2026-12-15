import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/net/api_exception.dart';
import '../core/net/cancel_token.dart';
import '../data/auth_repository.dart';
import '../domain/entities.dart';
import 'layout/adaptive.dart';
import 'providers.dart';

enum AuthPhase { restoring, signedOut, starting, waiting, signedIn }

/// Why the sign-in screen shows a message.
enum AuthNotice { none, denied, expired, failed, sessionExpired }

class AuthState {
  const AuthState(this.phase, {this.code, this.user, this.notice = AuthNotice.none});

  final AuthPhase phase;

  /// The code being approved (phase `waiting`).
  final DeviceCode? code;
  final AuthUser? user;
  final AuthNotice notice;

  bool get isSignedIn => phase == AuthPhase.signedIn;
}

/// Sign-in state machine: restoring -> signedOut -> starting -> waiting -> signedIn, and back to signedOut on sign-out
/// or when any call answers 401. Device login runs through the system browser; the app polls until the user approves.
class AuthController extends Notifier<AuthState> {
  CancelToken? _cancel;
  int _attempt = 0;
  bool _expiring = false;

  @override
  AuthState build() {
    ref.onDispose(() => _cancel?.cancel());
    unawaited(Future.microtask(_restore));
    return const AuthState(AuthPhase.restoring);
  }

  AuthRepository get _repo => ref.read(authRepositoryProvider);

  /// Shows the app at once when a token exists (works offline), then confirms it in the background.
  Future<void> _restore() async {
    if (!await _repo.hasToken()) {
      _set(const AuthState(AuthPhase.signedOut));
      return;
    }
    _set(const AuthState(AuthPhase.signedIn));
    try {
      final user = await _repo.currentUser();
      if (state.isSignedIn) _set(AuthState(AuthPhase.signedIn, user: user));
    } on ApiException {
      // 401 is handled by onUnauthorized; any other failure (offline) leaves the signed-in state as it is.
    }
  }

  void _set(AuthState s) {
    if (ref.mounted) state = s;
  }

  /// Starts the device login. Ignored while one is already running (double tap).
  Future<void> startSignIn() async {
    if (state.phase == AuthPhase.starting || state.phase == AuthPhase.waiting) return;
    final attempt = ++_attempt;
    _cancel?.cancel();
    final cancel = _cancel = CancelToken();
    _set(const AuthState(AuthPhase.starting));
    try {
      final code = await _repo.startLogin('android', cancel: cancel);
      if (attempt != _attempt) return;
      _set(AuthState(AuthPhase.waiting, code: code));
      // A TV has no useful browser: it shows a QR code and the user approves on the phone.
      if (!ref.read(isTvProvider)) await openBrowser();
      final outcome = await _repo.awaitApproval(code, cancel: cancel);
      if (attempt != _attempt) return;
      switch (outcome) {
        case LoginOutcome.approved:
          _set(const AuthState(AuthPhase.signedIn));
          unawaited(_loadUser());
        case LoginOutcome.denied:
          _set(const AuthState(AuthPhase.signedOut, notice: AuthNotice.denied));
        case LoginOutcome.expired:
          _set(const AuthState(AuthPhase.signedOut, notice: AuthNotice.expired));
      }
    } on ApiException catch (e) {
      if (attempt != _attempt || e.kind == ApiErrorKind.cancelled) return;
      _set(const AuthState(AuthPhase.signedOut, notice: AuthNotice.failed));
    }
  }

  Future<void> _loadUser() async {
    try {
      final user = await _repo.currentUser();
      if (state.isSignedIn) _set(AuthState(AuthPhase.signedIn, user: user));
    } on ApiException {
      // Name is cosmetic.
    }
  }

  /// Opens (or re-opens) the Hub approval page with the code pre-filled.
  Future<void> openBrowser() async {
    final code = state.code;
    if (code == null) return;
    final uri = code.verificationUri.replace(queryParameters: {...code.verificationUri.queryParameters, 'code': code.userCode});
    await ref.read(urlOpenerProvider)(uri);
  }

  void cancelSignIn() {
    _attempt++;
    _cancel?.cancel();
    _set(const AuthState(AuthPhase.signedOut));
  }

  Future<void> signOut() async {
    _attempt++;
    _cancel?.cancel();
    await _repo.signOut();
    await ref.read(positionSyncProvider).clear();
    _set(const AuthState(AuthPhase.signedOut));
    ref.invalidate(videoListProvider);
    ref.invalidate(positionsProvider);
  }

  /// Called by the HTTP client on any 401: drop the session and return to sign-in. Idempotent when several requests
  /// fail at once.
  void onUnauthorized() {
    if (_expiring || !ref.mounted || state.phase == AuthPhase.signedOut) return;
    _expiring = true;
    () async {
      try {
        _attempt++;
        await _repo.clearLocalSession();
        await ref.read(positionSyncProvider).clear();
        _set(const AuthState(AuthPhase.signedOut, notice: AuthNotice.sessionExpired));
        ref.invalidate(videoListProvider);
        ref.invalidate(positionsProvider);
      } finally {
        _expiring = false;
      }
    }();
  }
}

final authControllerProvider = NotifierProvider<AuthController, AuthState>(AuthController.new);
