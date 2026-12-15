import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Where the Hub access token and the sync device id live. Implementations must keep the token out of logs and backups.
abstract interface class TokenStore {
  Future<String?> readToken();
  Future<void> writeToken(String token);
  Future<void> clearToken();

  /// Stable id of this install for the sync protocol (`[A-Za-z0-9._-]`, at most 40 characters).
  Future<String?> readDeviceId();
  Future<void> writeDeviceId(String id);
}

class SecureTokenStore implements TokenStore {
  SecureTokenStore([FlutterSecureStorage? storage])
      : _s = storage ?? const FlutterSecureStorage(); // Android Keystore backed

  final FlutterSecureStorage _s;
  static const _tokenKey = 'oly.hub.token';
  static const _deviceKey = 'oly.device.id';

  @override
  Future<String?> readToken() => _s.read(key: _tokenKey);

  @override
  Future<void> writeToken(String token) => _s.write(key: _tokenKey, value: token);

  @override
  Future<void> clearToken() => _s.delete(key: _tokenKey);

  @override
  Future<String?> readDeviceId() => _s.read(key: _deviceKey);

  @override
  Future<void> writeDeviceId(String id) => _s.write(key: _deviceKey, value: id);
}

class MemoryTokenStore implements TokenStore {
  String? token;
  String? deviceId;

  @override
  Future<String?> readToken() async => token;

  @override
  Future<void> writeToken(String value) async => token = value;

  @override
  Future<void> clearToken() async => token = null;

  @override
  Future<String?> readDeviceId() async => deviceId;

  @override
  Future<void> writeDeviceId(String id) async => deviceId = id;
}
