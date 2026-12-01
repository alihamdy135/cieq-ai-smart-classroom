import 'dart:convert';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:http/http.dart' as http;
import '../models/telemetry.dart';

class ApiClient {
  ApiClient({http.Client? client}) : _client = client ?? http.Client();
  final http.Client _client;
  static const apiBase = String.fromEnvironment(
    'CIEQ_API_BASE_URL',
    defaultValue: 'https://cieq-ai-backend.vercel.app/api',
  );

  Uri _uri(String path, [Map<String, String>? query]) {
    final root = apiBase.replaceFirst(RegExp(r'/$'), '');
    return Uri.parse('$root$path').replace(queryParameters: query);
  }

  Future<Map<String, dynamic>?> latest() async {
    final response = await _client.get(_uri('/telemetry/latest', {'roomId': 'classroom-01'})).timeout(const Duration(seconds: 6));
    if (response.statusCode != 200) throw Exception('API ${response.statusCode}');
    final body = jsonDecode(response.body) as Map<String, dynamic>;
    return body['item'] as Map<String, dynamic>?;
  }

  Future<List<TelemetryReading>> history() async {
    final response = await _client.get(_uri('/telemetry', {'roomId': 'classroom-01', 'limit': '80'})).timeout(const Duration(seconds: 6));
    if (response.statusCode != 200) throw Exception('API ${response.statusCode}');
    final body = jsonDecode(response.body) as Map<String, dynamic>;
    return (body['items'] as List<dynamic>)
        .whereType<Map<String, dynamic>>()
        .map(TelemetryReading.fromJson)
        .toList();
  }

  Future<Map<String, dynamic>> analytics() async {
    final response = await _client.get(_uri('/analytics')).timeout(const Duration(seconds: 6));
    if (response.statusCode != 200) throw Exception('API ${response.statusCode}');
    return jsonDecode(response.body) as Map<String, dynamic>;
  }

  Future<String?> predict(TelemetryReading reading) async {
    final response = await _client.post(_uri('/predict'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({
          'temperatureC': reading.temperatureC,
          'humidityPct': reading.humidityPct,
          'illuminanceLux': reading.illuminanceLux,
          'noiseDbA': reading.noiseDbA,
          'mq135AdcRaw': reading.mq135AdcRaw,
          'occupied': reading.occupied,
        })).timeout(const Duration(seconds: 6));
    if (response.statusCode != 200) return null;
    return (jsonDecode(response.body) as Map<String, dynamic>)['label']?.toString();
  }

  Future<void> sendControl(Map<String, dynamic> command) async {
    final user = FirebaseAuth.instance.currentUser;
    if (user == null) throw Exception('Sign in before sending control commands.');
    final token = await user.getIdToken();
    final response = await _client
        .post(_uri('/control'),
            headers: {'Content-Type': 'application/json', 'Authorization': 'Bearer $token'},
            body: jsonEncode(command))
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 201) throw Exception('Control command was not accepted (${response.statusCode}).');
  }
}

