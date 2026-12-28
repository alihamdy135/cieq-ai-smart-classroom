import 'dart:convert';
import 'dart:math';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:http/http.dart' as http;
import '../models/telemetry.dart';

class ApiClient {
  ApiClient({http.Client? client}) : _client = client ?? http.Client();
  final http.Client _client;
  static const apiBase = String.fromEnvironment(
    'CIEQ_API_BASE_URL',
    defaultValue: 'http://127.0.0.1:3000/api',
  );
  String roomId = const String.fromEnvironment(
    'CIEQ_ROOM_ID',
    defaultValue: 'room-001',
  );
  String role = 'teacher';

  Uri _uri(String path, [Map<String, String>? query]) {
    final root = apiBase.replaceFirst(RegExp(r'/$'), '');
    return Uri.parse('$root$path').replace(queryParameters: query);
  }

  Future<Map<String, String>> _headers({bool json = false}) async {
    final headers = <String, String>{'Accept': 'application/json'};
    if (json) headers['Content-Type'] = 'application/json';
    final user = FirebaseAuth.instance.currentUser;
    if (user == null)
      throw StateError('Sign in with a teacher or admin account first.');
    final token = await user.getIdToken();
    if (token == null || token.isEmpty)
      throw StateError('Firebase did not provide an ID token.');
    headers['Authorization'] = 'Bearer $token';
    return headers;
  }

  Future<Map<String, dynamic>?> latest() async {
    final response = await _client
        .get(_uri('/v1/rooms/$roomId/latest'), headers: await _headers())
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) throw _apiError(response);
    final body = jsonDecode(response.body) as Map<String, dynamic>;
    final item = body['item'];
    return item is Map<String, dynamic>
        ? {...item, '_stale': body['stale'] == true}
        : null;
  }

  Future<List<String>> rooms() async {
    final response = await _client
        .get(_uri('/v1/rooms'), headers: await _headers())
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) throw _apiError(response);
    final body = jsonDecode(response.body) as Map<String, dynamic>;
    role = body['role'] == 'admin' ? 'admin' : 'teacher';
    final items = body['rooms'];
    return items is List ? items.whereType<String>().toList() : const [];
  }

  Future<List<TelemetryReading>> history({
    int limit = 80,
    DateTime? from,
    DateTime? to,
  }) async {
    final query = <String, String>{'limit': '$limit'};
    if (from != null) query['from'] = from.toUtc().toIso8601String();
    if (to != null) query['to'] = to.toUtc().toIso8601String();
    final response = await _client
        .get(
          _uri('/v1/rooms/$roomId/history', query),
          headers: await _headers(),
        )
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) throw _apiError(response);
    final body = jsonDecode(response.body) as Map<String, dynamic>;
    final values = body['items'];
    if (values is! List) return const [];
    return values
        .whereType<Map<String, dynamic>>()
        .map(TelemetryReading.fromJson)
        .toList();
  }

  Future<Map<String, dynamic>> settings() async {
    final response = await _client
        .get(_uri('/v1/rooms/$roomId/settings'), headers: await _headers())
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) throw _apiError(response);
    return jsonDecode(response.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> deviceStatus() async {
    final response = await _client
        .get(_uri('/v1/rooms/$roomId/status'), headers: await _headers())
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) throw _apiError(response);
    return jsonDecode(response.body) as Map<String, dynamic>;
  }

  Future<List<Map<String, dynamic>>> notifications({int limit = 20}) async {
    final response = await _client
        .get(
          _uri('/v1/rooms/$roomId/notifications', {'limit': '$limit'}),
          headers: await _headers(),
        )
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) throw _apiError(response);
    final body = jsonDecode(response.body) as Map<String, dynamic>;
    final items = body['items'];
    return items is List
        ? items.whereType<Map<String, dynamic>>().toList()
        : const [];
  }

  Future<Map<String, dynamic>> modelInfo() async {
    final response = await _client
        .get(_uri('/v1/rooms/$roomId/model'), headers: await _headers())
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) throw _apiError(response);
    return jsonDecode(response.body) as Map<String, dynamic>;
  }

  Future<List<Map<String, dynamic>>> adminModels() async {
    final response = await _client
        .get(_uri('/v1/admin/models'), headers: await _headers())
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) throw _apiError(response);
    final body = jsonDecode(response.body) as Map<String, dynamic>;
    final releases = body['releases'];
    return releases is List
        ? releases.whereType<Map<String, dynamic>>().toList()
        : const [];
  }

  Future<Map<String, dynamic>> approveModel(String modelVersion) async {
    final response = await _client
        .post(
          _uri('/v1/admin/models/${Uri.encodeComponent(modelVersion)}/approve'),
          headers: await _headers(),
        )
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) throw _apiError(response);
    return jsonDecode(response.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> saveSettings({
    required int expectedVersion,
    required Map<String, dynamic> settings,
  }) async {
    final response = await _client
        .put(
          _uri('/v1/rooms/$roomId/settings'),
          headers: await _headers(json: true),
          body: jsonEncode({
            'expected_version': expectedVersion,
            'settings': settings,
          }),
        )
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) throw _apiError(response);
    return jsonDecode(response.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> sendCommand(Map<String, dynamic> command) async {
    final response = await _client
        .post(
          _uri('/v1/rooms/$roomId/commands'),
          headers: await _headers(json: true),
          body: jsonEncode(command),
        )
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 202 && response.statusCode != 200)
      throw _apiError(response);
    return jsonDecode(response.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> requestSync() async => sendCommand({
    'command_id': _newUuid(),
    'type': 'sync_now',
    'expires_at': DateTime.now()
        .toUtc()
        .add(const Duration(minutes: 2))
        .toIso8601String(),
  });

  Future<Map<String, dynamic>> commandStatus(String commandId) async {
    final response = await _client
        .get(
          _uri('/v1/rooms/$roomId/commands/$commandId'),
          headers: await _headers(),
        )
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) throw _apiError(response);
    return jsonDecode(response.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> sendFeedback(
    Map<String, dynamic> feedback,
  ) async {
    final response = await _client
        .post(
          _uri('/v1/rooms/$roomId/feedback'),
          headers: await _headers(json: true),
          body: jsonEncode(feedback),
        )
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 201 && response.statusCode != 200)
      throw _apiError(response);
    return jsonDecode(response.body) as Map<String, dynamic>;
  }

  Future<List<Map<String, dynamic>>> teacherMessages({int limit = 50}) async {
    final response = await _client
        .get(
          _uri('/v1/rooms/$roomId/messages', {'limit': '$limit'}),
          headers: await _headers(),
        )
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) throw _apiError(response);
    final body = jsonDecode(response.body) as Map<String, dynamic>;
    final items = body['items'];
    return items is List
        ? items.whereType<Map<String, dynamic>>().toList()
        : const [];
  }

  Future<Map<String, dynamic>> submitTeacherMessage({
    required String text,
    required String kind,
  }) async {
    final response = await _client
        .post(
          _uri('/v1/rooms/$roomId/messages'),
          headers: await _headers(json: true),
          body: jsonEncode({
            'message_id': _newUuid(),
            'kind': kind,
            'text': text.trim(),
          }),
        )
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 201 && response.statusCode != 200) {
      throw _apiError(response);
    }
    return jsonDecode(response.body) as Map<String, dynamic>;
  }

  Future<void> sendMobileNoise(double dbfs, DateTime sampledAt) async {
    final response = await _client
        .post(
          _uri('/v1/rooms/$roomId/microphone'),
          headers: await _headers(json: true),
          body: jsonEncode({
            'sample_id': _newUuid(),
            'sampled_at': sampledAt.toUtc().toIso8601String(),
            'dbfs': dbfs,
            'source': 'mobile_microphone',
          }),
        )
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 201 && response.statusCode != 200) {
      throw _apiError(response);
    }
  }

  Exception _apiError(http.Response response) {
    try {
      final body = jsonDecode(response.body);
      final error = body is Map ? body['error'] : null;
      final message = error is Map ? error['message'] : null;
      if (message is String && message.isNotEmpty) return Exception(message);
    } catch (_) {}
    return Exception('API request failed (${response.statusCode}).');
  }
}

String _newUuid() {
  final random = Random.secure();
  final bytes = List<int>.generate(16, (_) => random.nextInt(256));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  final hex = bytes
      .map((value) => value.toRadixString(16).padLeft(2, '0'))
      .join();
  return '${hex.substring(0, 8)}-${hex.substring(8, 12)}-${hex.substring(12, 16)}-${hex.substring(16, 20)}-${hex.substring(20, 32)}';
}
